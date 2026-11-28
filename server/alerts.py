"""Alert tracker with hysteresis (3 in, 3 out) and rule-based recommendations."""
from typing import Dict, List


class AlertTracker:
    def __init__(self, confirm_n: int = 3):
        self.confirm_n = confirm_n
        self.bad_streak: Dict[str, int] = {}
        self.good_streak: Dict[str, int] = {}
        self.active: Dict[str, dict] = {}
        self.history: List[dict] = []
        self._next_id = 1

    def update(self, asset_state: dict, now_ms: int):
        aid = asset_state["asset_id"]
        status = asset_state["status"]
        is_good = status in ("HEALTHY", "IDLE")

        if is_good:
            self.bad_streak[aid] = 0
            self.good_streak[aid] = self.good_streak.get(aid, 0) + 1
            if aid in self.active and self.good_streak[aid] >= self.confirm_n:
                del self.active[aid]
        else:
            self.good_streak[aid] = 0
            self.bad_streak[aid] = self.bad_streak.get(aid, 0) + 1
            if self.bad_streak[aid] >= self.confirm_n:
                severity = "critical" if status == "PLANT_FAULT" else "warn"
                cause = asset_state["cause"]
                site = asset_state.get("site", aid)
                name = asset_state.get("name", aid)
                if status == "PLANT_FAULT":
                    unit = asset_state.get("unit", "mW" if aid == "BENCH-01" else "kW")
                    val = asset_state["last"]["value_kw"] if asset_state.get("last") else 0.0
                    exp = asset_state.get("expected_kw")
                    text = f"PLANT_FAULT at {name} ({site}): {val:.1f} {unit} vs {exp:.1f} {unit} expected" if exp is not None else f"PLANT_FAULT at {name} ({site})"
                elif status == "LIKELY_COMMS":
                    text = f"Likely comms loss at {name} ({site})"
                elif status == "UNDERPERFORMING":
                    text = f"Underperforming at {name} ({site}) (ratio {asset_state.get('ratio')})"
                elif status == "CANT_TELL":
                    text = f"Can't tell (plant vs pipe) at {name} ({site}) — confirm on site"
                else:
                    text = f"Suspect data at {name} ({site})"

                if aid not in self.active:
                    alert = {
                        "id": self._next_id,
                        "ts": now_ms,
                        "asset_id": aid,
                        "severity": severity,
                        "cause": cause,
                        "text": text,
                        "since_s": 0,
                    }
                    self._next_id += 1
                    self.active[aid] = alert
                    self.history.insert(0, alert)
                    self.history = self.history[:20]
                else:
                    self.active[aid]["severity"] = severity
                    self.active[aid]["cause"] = cause
                    self.active[aid]["text"] = text
                    self.active[aid]["since_s"] = int((now_ms - self.active[aid]["ts"]) / 1000)

    def get_alerts(self, now_ms: int) -> List[dict]:
        out = []
        for aid, a in self.active.items():
            item = dict(a)
            item["since_s"] = max(0, int((now_ms - a["ts"]) / 1000))
            out.append(item)
        sev_rank = {"critical": 0, "warn": 1}
        out.sort(key=lambda x: (sev_rank.get(x.get("severity"), 2), -x["ts"]))
        return out[:10]


def build_recommendations(assets: List[dict], fleet: dict, registry_assets: List[dict]) -> List[dict]:
    """Generate decision-support recommendations per Section 6.4."""
    recs: List[dict] = []
    cfg_by_id = {a["id"]: a for a in registry_assets}

    for a in assets:
        aid = a["asset_id"]
        site = a.get("site", aid)
        st = a["status"]
        if st == "PLANT_FAULT":
            exp = a.get("expected_kw") or 0.0
            val = (a.get("last") or {}).get("value_kw") or 0.0
            loss = max(0.0, exp - val)
            recs.append({
                "priority": 1,
                "asset_id": aid,
                "text": f"Dispatch maintenance to {site}. Estimated loss {loss:.0f} kW.",
            })
        elif st in ("LIKELY_COMMS", "OFFLINE"):
            est = a.get("estimate")
            if est:
                recs.append({
                    "priority": 1,
                    "asset_id": aid,
                    "text": f"Check the data link at {site} first. Output unknown (estimate {est['lo_kw']:.0f} to {est['hi_kw']:.0f} kW). Do not dispatch a crew until confirmed.",
                })
            else:
                recs.append({
                    "priority": 2,
                    "asset_id": aid,
                    "text": f"Check the data link at {site} first. Do not dispatch a crew until confirmed.",
                })
        elif st in ("SUSPECT", "CANT_TELL"):
            recs.append({
                "priority": 2,
                "asset_id": aid,
                "text": f"Verify {aid} at {site} on site or with a second source.",
            })

    gap_range = fleet.get("gap_range_kw", [0.0, 0.0])
    gap_conf = fleet.get("gap_confirmed_kw")
    if gap_range[0] > 0:
        # Deficit even at upper end of unreported estimate
        for a in assets:
            if a["firmness"] == "firm" and a["trust"] == "LIVE" and a["status"] in ("HEALTHY", "IDLE") and a.get("last"):
                ref_kw = cfg_by_id.get(a["asset_id"], {}).get("ref_kw") or 0.0
                headroom = ref_kw - (a["last"]["value_kw"] or 0.0)
                if headroom > 20.0:
                    recs.append({
                        "priority": 2,
                        "asset_id": a["asset_id"],
                        "text": f"Operator may consider raising {a['name']} output by up to {headroom:.0f} kW if operationally possible.",
                    })
    elif gap_conf is not None and gap_conf < -50.0:
        surplus = abs(gap_conf)
        recs.append({
            "priority": 3,
            "asset_id": "FLEET",
            "text": f"{surplus:.0f} kW surplus (advice). Flexible loads such as irrigation pumping could be shifted here.",
        })

    recs.append({
        "priority": 3,
        "asset_id": "FLEET",
        "text": "Decision support only. This system does not control equipment.",
    })
    return recs
