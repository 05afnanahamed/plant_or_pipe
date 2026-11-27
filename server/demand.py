"""Synthetic daily demand profile (tagged SIMULATED; not real grid data)."""
import math


def demand_kw(sim_hour: float, peak_kw: float = 9000.0) -> float:
    """Return synthetic fleet demand (kW) for a given hour of day [0, 24).

    Models a typical diurnal load curve with morning ramp and evening peak (~19:00).
    """
    morning_bump = 0.12 * math.exp(-((sim_hour - 9.5) ** 2) / 6.0)
    evening_peak = 0.38 * math.exp(-((sim_hour - 19.5) ** 2) / 10.0)
    base = 0.50 + 0.08 * math.sin(2.0 * math.pi * (sim_hour - 8.0) / 24.0)
    frac = min(1.0, max(0.35, base + morning_bump + evening_peak))
    return round(peak_kw * frac, 1)
