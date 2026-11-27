"""Independent weather/plan feed for expected-output calculation."""
import json
import math
import os
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

import pandas as pd

from server.expected import (
    biomass_expected,
    hydro_expected,
    solar_expected,
    wind_expected,
    wind_speed,
)


class WeatherFeed:
    """Provides independent irradiance & module temperature (from dataset or fallback)."""

    def __init__(self, data_dir: str = "data"):
        self.data_dir = data_dir
        self.solar_series: Dict[int, pd.DataFrame] = {}
        self.solar_k: Dict[str, float] = {"SOL-01": 45.0, "SOL-02": 30.0}
        self._load_solar_fit()
        self._load_weather_csvs()

    def _load_solar_fit(self):
        fit_path = os.path.join(self.data_dir, "solar_fit.json")
        if os.path.exists(fit_path):
            try:
                with open(fit_path, "r", encoding="utf-8") as f:
                    fit = json.load(f)
                if "plant1" in fit and "k_rescaled" in fit["plant1"]:
                    self.solar_k["SOL-01"] = float(fit["plant1"]["k_rescaled"])
                if "plant2" in fit and "k_rescaled" in fit["plant2"]:
                    self.solar_k["SOL-02"] = float(fit["plant2"]["k_rescaled"])
            except Exception:
                pass

    def _load_weather_csvs(self):
        for n in (1, 2):
            path = os.path.join(self.data_dir, f"Plant_{n}_Weather_Sensor_Data.csv")
            if os.path.exists(path):
                try:
                    df = pd.read_csv(path)
                    df["DATE_TIME"] = pd.to_datetime(df["DATE_TIME"], format="mixed")
                    df = df.sort_values("DATE_TIME").reset_index(drop=True)
                    self.solar_series[n] = df
                except Exception:
                    pass

    def reload_fit(self):
        self._load_solar_fit()
        self._load_weather_csvs()

    def solar_weather(self, sim_dt: datetime, plant_num: int = 1) -> Tuple[float, float]:
        """Return (irradiation, module_temperature_C) at sim_dt."""
        df = self.solar_series.get(plant_num)
        if df is not None and not df.empty:
            ts = pd.Timestamp(sim_dt)
            idx = df["DATE_TIME"].searchsorted(ts)
            if idx <= 0:
                row = df.iloc[0]
                return float(row["IRRADIATION"]), float(row["MODULE_TEMPERATURE"])
            if idx >= len(df):
                row = df.iloc[-1]
                return float(row["IRRADIATION"]), float(row["MODULE_TEMPERATURE"])
            r0 = df.iloc[idx - 1]
            r1 = df.iloc[idx]
            dt_total = (r1["DATE_TIME"] - r0["DATE_TIME"]).total_seconds()
            if dt_total <= 0 or dt_total > 1800:
                return float(r0["IRRADIATION"]), float(r0["MODULE_TEMPERATURE"])
            alpha = (ts - r0["DATE_TIME"]).total_seconds() / dt_total
            g = float(r0["IRRADIATION"]) * (1 - alpha) + float(r1["IRRADIATION"]) * alpha
            tmod = float(r0["MODULE_TEMPERATURE"]) * (1 - alpha) + float(r1["MODULE_TEMPERATURE"]) * alpha
            return g, tmod

        # Deterministic clear-sky fallback if CSV not present
        hour = sim_dt.hour + sim_dt.minute / 60.0 + sim_dt.second / 3600.0
        if hour < 6.0 or hour > 18.5:
            return 0.0, 24.0
        g = max(0.0, math.sin(math.pi * (hour - 6.0) / 12.5))
        tmod = 25.0 + 30.0 * g
        return g, tmod


def sim_datetime(ts_ms: int, clock_cfg: dict) -> datetime:
    """Convert wall-clock epoch ms into wrapped simulated datetime."""
    t0_ms = clock_cfg["t0_ms"]
    speed = clock_cfg["speed"]
    ds = datetime.fromisoformat(clock_cfg["dataset_start"])
    ss = datetime.fromisoformat(clock_cfg["sim_start"])
    span_s = clock_cfg["dataset_days"] * 86400.0
    offset_s = (ss - ds).total_seconds() + ((ts_ms - t0_ms) / 1000.0) * speed
    wrapped_s = offset_s % span_s
    return ds + timedelta(seconds=wrapped_s)


def expected_for_asset(
    asset_cfg: dict,
    ts_ms: int,
    clock_cfg: dict,
    weather_feed: Optional[WeatherFeed] = None,
) -> Optional[float]:
    """Compute expected output (kW for fleet assets, mW for bench) at wall ts_ms."""
    atype = asset_cfg["type"]
    if atype == "bench":
        return float(asset_cfg.get("nominal_mw") or 900.0)

    sim_dt = sim_datetime(ts_ms, clock_cfg)
    sim_hour = sim_dt.hour + sim_dt.minute / 60.0 + sim_dt.second / 3600.0
    t_sec = (ts_ms - clock_cfg["t0_ms"]) / 1000.0

    if atype == "solar":
        plant_num = 2 if asset_cfg["id"].endswith("02") else 1
        feed = weather_feed or WeatherFeed()
        g, tmod = feed.solar_weather(sim_dt, plant_num=plant_num)
        k = asset_cfg.get("solar_k") or feed.solar_k.get(asset_cfg["id"], 45.0)
        return solar_expected(g, tmod, k)
    if atype == "wind":
        v = wind_speed(sim_hour, t_sec)
        return wind_expected(v, asset_cfg["ref_kw"])
    if atype == "hydro":
        return hydro_expected(
            asset_cfg.get("q_plan_m3s", 0.96),
            asset_cfg.get("head_m", 100.0),
            asset_cfg.get("eta", 0.85),
        )
    if atype == "biomass":
        return biomass_expected(
            asset_cfg.get("feed_kg_s", 0.5),
            asset_cfg.get("cv_kj_kg", 15000.0),
            asset_cfg.get("eta", 0.20),
        )
    return None
