"""In-memory per-asset state, fleet aggregation, and metrics computation."""
import statistics
import threading
import time
from collections import deque
from typing import Dict, List, Optional

from server.alerts import AlertTracker, build_recommendations
from server.demand import demand_kw
from server.diagnose import CFG, classify, estimate_range, ratio
from server.outlook import build_outlook
from server.weather_feed import WeatherFeed, expected_for_asset, sim_datetime


class AssetRuntime:
    def __init__(self, cfg: dict, window: int = 5, flatline_n: int = 10):
        self.cfg = cfg
        self.gateway_id: Optional[str] = None
        self.last_ts_ms: Optional[int] = None
        self.last_recv_ms: Optional[int] = None
        self.last_hb_ms: Optional[int] = None
        self.last_value: Optional[float] = None
        self.last_q: str = "good"
        self.last_tag: str = cfg.get("tag", "SIMULATED")
        self.last_backfilled: bool = False
        self.last_extra: dict = {}
        self.actuals = deque(maxlen=window)
        self.expecteds = deque(maxlen=window)
        self.recent_vals = deque(maxlen=flatline_n)
        self.recent_exps = deque(maxlen=flatline_n)
        self.fresh_recv_ms = deque(maxlen=1200)
        self.r_last: Optional[float] = None
        self.first_seen_ms: Optional[int] = None
        self.seq_min: Optional[int] = None
        self.seq_max: Optional[int] = None
        self.received_count: int = 0


class FleetEngine:
    def __init__(self, registry: dict, db, weather_feed: Optional[WeatherFeed] = None):
        self.registry = registry
        self.db = db
        self.weather_feed = weather_feed or WeatherFeed()
        self.lock = threading.Lock()
        self.t0_ms = int(time.time() * 1000)

        clock_base = registry.get("clock", {})
        self.clock_cfg = {
            "t0_ms": self.t0_ms,
            "sim_start": clock_base.get("sim_start", "2020-05-18T00:00:00"),
            "speed": clock_base.get("speed", 300),
            "dataset_start": clock_base.get("dataset_start", "2020-05-15T00:00:00"),
            "dataset_days": clock_base.get("dataset_days", 34),
        }

        th = registry.get("thresholds", {})
        self.cfg = {
            "stale_after_s": float(th.get("stale_after_s", CFG["stale_after_s"])),
            "offline_after_s": float(th.get("offline_after_s", CFG["offline_after_s"])),
            "min_expected_frac": float(th.get("min_expected_frac", CFG["min_expected_frac"])),
            "underperf_ratio": float(th.get("underperf_ratio", CFG["underperf_ratio"])),
            "fault_ratio": float(th.get("fault_ratio", CFG["fault_ratio"])),
            "window": int(th.get("window", CFG["window"])),
            "flatline_n": int(th.get("flatline_n", 10)),
        }

        self.assets_cfg: List[dict] = registry["assets"]
        self.runtimes: Dict[str, AssetRuntime] = {
            a["id"]: AssetRuntime(self.cfg_for(a), self.cfg["window"], self.cfg["flatline_n"])
            for a in self.assets_cfg
        }
        self.alerts = AlertTracker(confirm_n=int(th.get("confirm_n", 3)))
        self.latency_ms = deque(maxlen=5000)
        self.commands: Dict[str, List[dict]] = {}
        self.inject_log: List[dict] = []
        self.unknown_asset_seconds = 0
        self.silent_asset_seconds = 0

    def cfg_for(self, a: dict) -> dict:
        return a

    def on_accept(
        self,
        gateway_id: str,
        asset_id: str,
        seq: int,
        ts_ms: int,
        recv_ms: int,
        value: float,
        unit: str,
        tag: str,
        q: str,
        extra: dict,
        backfilled: bool,
    ):
        with self.lock:
            rt = self.runtimes.get(asset_id)
            if not rt:
                return
            rt.gateway_id = gateway_id
            rt.received_count += 1
            if rt.first_seen_ms is None:
                rt.first_seen_ms = recv_ms
            if rt.seq_min is None or seq < rt.seq_min:
                rt.seq_min = seq
            if rt.seq_max is None or seq > rt.seq_max:
                rt.seq_max = seq

            if not backfilled:
                self.latency_ms.append(max(0, recv_ms - ts_ms))
                rt.fresh_recv_ms.append(recv_ms)

            # Update latest only if this reading is newer or equal in timestamp
            if rt.last_ts_ms is None or ts_ms >= rt.last_ts_ms:
                exp = expected_for_asset(rt.cfg, ts_ms, self.clock_cfg, self.weather_feed)
                rt.last_ts_ms = ts_ms
                rt.last_recv_ms = recv_ms
                rt.last_value = float(value)
                rt.last_q = q
                rt.last_tag = tag
                rt.last_backfilled = backfilled
                rt.last_extra = extra or {}

                if not backfilled and exp is not None:
                    rt.actuals.append(float(value))
                    rt.expecteds.append(float(exp))
                    rt.recent_vals.append(float(value))
                    rt.recent_exps.append(float(exp))

    def queue_command(self, asset_id: str, fault: str) -> dict:
        now_ms = int(time.time() * 1000)
        with self.lock:
            rt = self.runtimes.get(asset_id)
            gw_id = (rt.gateway_id if rt and rt.gateway_id else f"gw-{asset_id.lower()}")
            self.commands.setdefault(gw_id, []).append({"cmd": fault, "asset_id": asset_id, "ts": now_ms})
            self.inject_log.append({"asset_id": asset_id, "fault": fault, "ts": now_ms, "gateway_id": gw_id})
            self.inject_log = self.inject_log[-200:]
            return {"queued": True, "gateway_id": gw_id, "asset_id": asset_id, "fault": fault, "ts": now_ms}

    def pop_commands(self, gateway_id: str) -> List[dict]:
        with self.lock:
            cmds = self.commands.pop(gateway_id, [])
            return cmds

    def record_heartbeat(self, gateway_id: str, asset_id: str, recv_ms: Optional[int] = None):
        now_ms = recv_ms or int(time.time() * 1000)
        with self.lock:
            rt = self.runtimes.get(asset_id)
            if rt:
                rt.gateway_id = gateway_id
                rt.last_hb_ms = now_ms

    def _is_flatline(self, rt: AssetRuntime) -> bool:
        n = self.cfg["flatline_n"]
        if len(rt.recent_vals) < n or len(rt.recent_exps) < n:
            return False
        if len(set(round(v, 4) for v in rt.recent_vals)) != 1:
            return False
        # Zero output (e.g. a real plant trip) is PLANT_FAULT, not a stuck sensor
        if abs(rt.recent_vals[-1]) < 1e-3:
            return False
        ref_kw = rt.cfg.get("ref_kw") or rt.cfg.get("nominal_mw") or 1000.0
        mean_exp = sum(rt.recent_exps) / len(rt.recent_exps)
        return mean_exp > 0.05 * ref_kw

    def build_state(self, now_ms: Optional[int] = None, advance: bool = True) -> dict:
        now_ms = now_ms or int(time.time() * 1000)
        sim_dt = sim_datetime(now_ms, self.clock_cfg)
        sim_hour = sim_dt.hour + sim_dt.minute / 60.0 + sim_dt.second / 3600.0

        with self.lock:
            asset_states = []
            bench_state = None
            confirmed_kw = 0.0
            firm_kw = 0.0
            variable_kw = 0.0
            est_lo_total = 0.0
            est_hi_total = 0.0
            unreported_assets = []
            health = {"live": 0, "stale": 0, "offline": 0, "suspect": 0}
            max_age_s = 0.0

            for a in self.assets_cfg:
                aid = a["id"]
                rt = self.runtimes[aid]
                exp_now = expected_for_asset(a, now_ms, self.clock_cfg, self.weather_feed)

                if rt.last_recv_ms is None:
                    age_s = 999.0
                    last_obj = None
                else:
                    age_s = max(0.0, (now_ms - rt.last_recv_ms) / 1000.0)
                    last_obj = {
                        "ts": rt.last_ts_ms,
                        "value_kw": round(rt.last_value, 2),
                        "age_s": round(age_s, 1),
                        "backfilled": rt.last_backfilled,
                    }

                ref = a.get("ref_kw") or a.get("nominal_mw")
                r_now = ratio(rt.actuals, rt.expecteds, ref, self.cfg) if rt.actuals else None
                flatline = self._is_flatline(rt)
                hb_age_s = (
                    max(0.0, (now_ms - rt.last_hb_ms) / 1000.0)
                    if rt.last_hb_ms is not None
                    else None
                )
                trust, status, cause, diag = classify(
                    age_s, r_now, rt.r_last, q_last=rt.last_q, flatline=flatline, cfg=self.cfg, hb_age_s=hb_age_s
                )

                if trust == "LIVE" and r_now is not None:
                    rt.r_last = r_now

                # Data availability % over last 10 real minutes
                cutoff_ms = now_ms - 600_000
                while rt.fresh_recv_ms and rt.fresh_recv_ms[0] < cutoff_ms:
                    rt.fresh_recv_ms.popleft()
                if rt.first_seen_ms is None:
                    avail_pct = 0.0
                else:
                    window_s = min(600.0, max(1.0, (now_ms - rt.first_seen_ms) / 1000.0))
                    expected_cnt = max(1.0, window_s / float(a.get("interval_s", 1)))
                    avail_pct = min(100.0, round(100.0 * len(rt.fresh_recv_ms) / expected_cnt, 1))

                if a["type"] == "bench":
                    bench_state = {
                        "asset_id": aid,
                        "name": a["name"],
                        "value_mw": round(rt.last_value, 1) if rt.last_value is not None and trust == "LIVE" else None,
                        "nominal_mw": a.get("nominal_mw"),
                        "ratio": round(r_now, 2) if r_now is not None else None,
                        "age_s": round(age_s, 1) if rt.last_recv_ms is not None else None,
                        "trust": trust,
                        "status": status,
                        "cause": cause,
                        "diagnosis": diag,
                        "v_V": rt.last_extra.get("v_V"),
                        "i_mA": rt.last_extra.get("i_mA"),
                        "tag": rt.last_tag,
                    }
                    if advance:
                        self.alerts.update(
                            {
                                "asset_id": aid,
                                "name": a["name"],
                                "site": a["site"],
                                "unit": "mW",
                                "status": status,
                                "cause": cause,
                                "ratio": bench_state["ratio"],
                                "expected_kw": exp_now,
                                "last": {"value_kw": rt.last_value or 0.0},
                            },
                            now_ms,
                        )
                    continue

                if rt.last_recv_ms is not None:
                    max_age_s = max(max_age_s, age_s)

                est_obj = None
                if trust in ("STALE", "OFFLINE", "SUSPECT"):
                    if advance:
                        self.silent_asset_seconds += 1
                    rng = estimate_range(exp_now, rt.r_last if rt.r_last is not None else 0.90, age_s=age_s)
                    if rng is not None:
                        lo, hi = round(rng[0], 1), round(rng[1], 1)
                        est_obj = {"lo_kw": lo, "hi_kw": hi, "label": "ESTIMATE, not measured"}
                        est_lo_total += lo
                        est_hi_total += hi
                    unreported_assets.append(aid)
                    if advance:
                        self.unknown_asset_seconds += 1
                else:
                    val = rt.last_value or 0.0
                    confirmed_kw += val
                    if a.get("firmness") == "firm":
                        firm_kw += val
                    else:
                        variable_kw += val

                health_key = trust.lower()
                if health_key in health:
                    health[health_key] += 1

                cap_factor = None
                if trust == "LIVE" and rt.last_value is not None and a.get("ref_kw"):
                    cap_factor = round(rt.last_value / a["ref_kw"], 2)

                st_obj = {
                    "asset_id": aid,
                    "name": a["name"],
                    "site": a["site"],
                    "type": a["type"],
                    "tag": rt.last_tag,
                    "firmness": a["firmness"],
                    "ref_kw": a.get("ref_kw"),
                    "last": last_obj,
                    "expected_kw": round(exp_now, 1) if exp_now is not None else None,
                    "ratio": (
                        round(r_now, 2)
                        if r_now is not None
                        else (round(rt.r_last, 2) if trust in ("STALE", "OFFLINE") and rt.r_last is not None else None)
                    ),
                    "cap_factor": cap_factor,
                    "availability_pct": avail_pct,
                    "trust": trust,
                    "status": status,
                    "cause": cause,
                    "diagnosis": diag,
                    "estimate": est_obj,
                }
                asset_states.append(st_obj)
                if advance:
                    self.alerts.update(st_obj, now_ms)

            peak_kw = float(self.registry.get("demand", {}).get("peak_kw", 9000.0))
            dem_kw = demand_kw(sim_hour, peak_kw)
            live_count = health["live"]
            conf_out = round(confirmed_kw, 1) if live_count > 0 else None
            gap_conf = round(dem_kw - confirmed_kw, 1) if live_count > 0 else None
            gap_rng = [
                round(dem_kw - (confirmed_kw + est_hi_total), 1),
                round(dem_kw - (confirmed_kw + est_lo_total), 1),
            ]
            ren_share = round(100.0 * min(1.0, confirmed_kw / dem_kw), 1) if (dem_kw > 0 and live_count > 0) else None

            fleet = {
                "confirmed_kw": conf_out,
                "reporting_count": live_count,
                "total_assets": len(asset_states),
                "unreported": {
                    "count": len(unreported_assets),
                    "assets": unreported_assets,
                    "est_lo_kw": round(est_lo_total, 1),
                    "est_hi_kw": round(est_hi_total, 1),
                },
                "firm_kw": round(firm_kw, 1) if live_count > 0 else None,
                "variable_kw": round(variable_kw, 1) if live_count > 0 else None,
                "demand_kw": dem_kw,
                "gap_confirmed_kw": gap_conf,
                "gap_range_kw": gap_rng,
                "renewable_share_pct": ren_share,
                "health": health,
                "max_age_s": round(max_age_s, 1),
            }

            recs = build_recommendations(asset_states, fleet, self.assets_cfg)
            ratios_by_id = {a["asset_id"]: a["ratio"] for a in asset_states}
            outlook = build_outlook(
                self.assets_cfg,
                ratios_by_id,
                now_ms,
                self.clock_cfg,
                self.weather_feed,
                peak_kw=peak_kw,
            )
            return {
                "server_ms": now_ms,
                "sim_time": sim_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "fleet": fleet,
                "assets": asset_states,
                "bench": bench_state,
                "alerts": self.alerts.get_alerts(now_ms),
                "recommendations": recs,
                "outlook": outlook,
                "ingest": dict(self.db.counters),
            }

    def get_metrics(self) -> dict:
        with self.lock:
            lats = sorted(self.latency_ms)
            n = len(lats)
            lat_stats = {
                "scope": "local network, non-backfilled readings",
                "count": n,
                "median_ms": round(statistics.median(lats), 1) if n else None,
                "p95_ms": round(lats[int(0.95 * (n - 1))], 1) if n else None,
                "worst_ms": round(max(lats), 1) if n else None,
            }
            comp = {}
            for aid, rt in self.runtimes.items():
                if rt.seq_min is not None and rt.seq_max is not None:
                    expected_seq = (rt.seq_max - rt.seq_min) + 1
                    comp[aid] = round(100.0 * min(1.0, rt.received_count / max(1, expected_seq)), 2)
                else:
                    comp[aid] = 0.0
            unk_pct = (
                round(100.0 * self.unknown_asset_seconds / self.silent_asset_seconds, 1)
                if self.silent_asset_seconds > 0
                else 100.0
            )
            return {
                "latency": lat_stats,
                "completeness_pct": comp,
                "ingest": dict(self.db.counters),
                "db_rows": self.db.total_rows(),
                "unknown_shown_as_unknown_pct": unk_pct,
                "inject_count": len(self.inject_log),
            }
