"""S3: 6-hour outlook (firm vs variable expected output scaled by current ratio, plus demand)."""
from typing import Dict, List

from server.demand import demand_kw
from server.weather_feed import WeatherFeed, expected_for_asset, sim_datetime


def build_outlook(
    assets_cfg: List[dict],
    ratios_by_id: Dict[str, float],
    now_ms: int,
    clock_cfg: dict,
    weather_feed: WeatherFeed,
    peak_kw: float = 9000.0,
) -> List[dict]:
    """Compute +1h to +6h outlook in simulated time.

    Uses oracle weather from the prototype dataset/model, labelled explicitly.
    """
    speed = max(1.0, float(clock_cfg.get("speed", 300)))
    points: List[dict] = []

    for offset_h in range(1, 7):
        # 1 simulated hour = 3600 / speed real seconds
        future_ms = now_ms + int((offset_h * 3600.0 / speed) * 1000.0)
        sim_dt = sim_datetime(future_ms, clock_cfg)
        sim_hour = sim_dt.hour + sim_dt.minute / 60.0 + sim_dt.second / 3600.0

        firm_kw = 0.0
        variable_kw = 0.0
        for a in assets_cfg:
            if not a.get("in_fleet_total", True):
                continue
            exp = expected_for_asset(a, future_ms, clock_cfg, weather_feed)
            if exp is None:
                continue
            r = ratios_by_id.get(a["id"])
            scale = max(0.0, min(1.05, r)) if r is not None else 1.0
            proj = exp * scale
            if a.get("firmness") == "firm":
                firm_kw += proj
            else:
                variable_kw += proj

        dem = demand_kw(sim_hour, peak_kw)
        points.append({
            "offset_h": offset_h,
            "sim_time": sim_dt.strftime("%Y-%m-%dT%H:%M"),
            "firm_kw": round(firm_kw, 1),
            "variable_kw": round(variable_kw, 1),
            "demand_kw": round(dem, 1),
            "label": "oracle weather, prototype stand-in",
        })
    return points
