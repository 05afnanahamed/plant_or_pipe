"""C4: Solar replay gateway (preserves real telemetry gaps; falls back to SIMULATED if CSV absent)."""
import json
import os
import random
import threading
import time
from datetime import datetime, timedelta

import pandas as pd
import requests

from gateway.sdk import Gateway
from server.weather_feed import WeatherFeed, expected_for_asset


class ReplaySolarAsset:
    def __init__(self, asset_cfg: dict, url: str, clock_cfg: dict, data_dir: str = "data"):
        self.cfg = asset_cfg
        self.aid = asset_cfg["id"]
        self.plant_num = 2 if self.aid.endswith("02") else 1
        self.clk = clock_cfg
        self.gw = Gateway("gw-" + self.aid.lower(), url)
        self.df = None
        self.scale = 1.0
        self.tag = "REPLAYED"
        self.fault = "clear"

        self._load_data(data_dir)

    def _load_data(self, data_dir: str):
        gen_path = os.path.join(data_dir, f"Plant_{self.plant_num}_Generation_Data.csv")
        fit_path = os.path.join(data_dir, "solar_fit.json")
        if os.path.exists(gen_path):
            g = pd.read_csv(gen_path)
            g["DATE_TIME"] = pd.to_datetime(g["DATE_TIME"], dayfirst=True, format="mixed")
            agg = (
                g.groupby("DATE_TIME")
                .agg(ac=("AC_POWER", "sum"), n_inv=("SOURCE_KEY", "nunique"))
                .reset_index()
            )
            agg = agg[agg["n_inv"] == agg["n_inv"].max()].sort_values("DATE_TIME").reset_index(drop=True)
            self.df = agg
            if os.path.exists(fit_path):
                with open(fit_path, "r", encoding="utf-8") as f:
                    fit = json.load(f)
                key = f"plant{self.plant_num}"
                if key in fit and "scale" in fit[key]:
                    self.scale = float(fit[key]["scale"])
            else:
                p99 = float(agg["ac"].quantile(0.99))
                self.scale = float(self.cfg["ref_kw"] / p99) if p99 > 0 else 1.0
            self.tag = "REPLAYED"
        else:
            # Honest fallback when Kaggle CSV is not present on disk
            self.tag = "SIMULATED"

    def _sim_dt(self, ts_ms: int) -> datetime:
        ds = datetime.fromisoformat(self.clk["dataset_start"])
        ss = datetime.fromisoformat(self.clk["sim_start"])
        span = self.clk["dataset_days"] * 86400.0
        off = (ss - ds).total_seconds() + ((ts_ms - self.clk["t0_ms"]) / 1000.0) * self.clk["speed"]
        return ds + timedelta(seconds=off % span)

    def _sample_value(self, sim_dt: datetime):
        if self.df is not None and not self.df.empty:
            ts = pd.Timestamp(sim_dt)
            idx = self.df["DATE_TIME"].searchsorted(ts)
            if idx <= 0 or idx >= len(self.df):
                return None
            r0 = self.df.iloc[idx - 1]
            r1 = self.df.iloc[idx]
            dt = (r1["DATE_TIME"] - r0["DATE_TIME"]).total_seconds()
            # Real telemetry gap: do NOT emit if bracketing rows are > 20 min apart
            if dt <= 0 or dt > 1200:
                return None
            alpha = (ts - r0["DATE_TIME"]).total_seconds() / dt
            ac = float(r0["ac"]) * (1.0 - alpha) + float(r1["ac"]) * alpha
            return max(0.0, ac * self.scale)

        # Synthetic clear-sky fallback (tagged SIMULATED) aligned with server expected_for_asset
        exp = expected_for_asset(self.cfg, int(time.time() * 1000), self.clk, WeatherFeed())
        if exp is None or exp <= 0:
            return 0.0
        return round(exp * random.uniform(0.98, 1.02), 2)

    def tick(self):
        for c in self.gw.commands():
            cmd = c.get("cmd") or c.get("fault")
            if cmd == "comms_cut":
                self.gw.link_up = False
            elif cmd == "comms_restore":
                self.gw.link_up = True
            elif cmd == "clear":
                self.fault = "clear"
                self.gw.link_up = True
            elif cmd == "meter_dead":
                self.fault = "meter_dead"

        if self.fault == "meter_dead":
            self.gw.heartbeat(self.aid)
            return

        ts = int(time.time() * 1000)
        val = self._sample_value(self._sim_dt(ts))
        if val is not None:
            self.gw.emit(self.aid, round(val, 2), "kW", self.tag)
        self.gw.flush()
        self.gw.heartbeat(self.aid)

    def loop(self):
        nxt = time.time()
        while True:
            try:
                self.tick()
            except Exception as ex:
                print(self.aid, "replay error:", ex)
            nxt += 1
            time.sleep(max(0, nxt - time.time()))


def run(url: str = "http://localhost:8000"):
    url = url.rstrip("/")
    clk = requests.get(url + "/api/clock", timeout=3).json()
    assets = requests.get(url + "/api/assets", timeout=3).json().get("assets", [])
    threads = []
    for a in assets:
        if a["type"] == "solar":
            t = threading.Thread(target=ReplaySolarAsset(a, url, clk).loop, daemon=True)
            t.start()
            threads.append(t)
            print("replay started:", a["id"])
    return threads
