"""Expected-output physics/empirical models (shared by server and simulators)."""
import math


def solar_expected(g: float, tmod: float, k: float, gamma: float = 0.004) -> float:
    """Temperature-corrected expected PV AC power (kW), aligned with IEC 61724-1 concept."""
    return max(0.0, k * g * (1.0 - gamma * (tmod - 25.0)))


def wind_expected(v: float, rated_kw: float, vin: float = 3.0, vr: float = 12.0, vout: float = 25.0) -> float:
    """Cubic wind turbine power curve with cut-in, rated, and cut-out wind speeds."""
    if v < vin or v >= vout:
        return 0.0
    if v >= vr:
        return float(rated_kw)
    return float(rated_kw) * (v ** 3 - vin ** 3) / (vr ** 3 - vin ** 3)


def hydro_expected(q_m3s: float, head_m: float = 100.0, eta: float = 0.85) -> float:
    """Mini-hydro expected power: eta * rho * g * Q * H / 1000 (kW)."""
    return eta * 1000.0 * 9.81 * q_m3s * head_m / 1000.0


def biomass_expected(feed_kg_s: float, cv_kj_kg: float = 15000.0, eta: float = 0.20) -> float:
    """Biomass expected power: feed_rate * calorific_value * efficiency (kJ/s = kW)."""
    return feed_kg_s * cv_kj_kg * eta


def wind_speed(sim_hour: float, t_sec: float) -> float:
    """Deterministic synthetic wind speed (m/s). Same function on server and simulator."""
    base = 7.0 + 3.0 * math.sin(2.0 * math.pi * (sim_hour - 14.0) / 24.0)
    gust = 0.8 * math.sin(t_sec / 7.0) + 0.5 * math.sin(t_sec / 3.1 + 1.3)
    return max(0.0, base + gust)
