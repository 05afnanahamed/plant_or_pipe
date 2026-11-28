"""Pure diagnostic functions implementing Section 6.3 decision table + heartbeat disambiguation (no I/O)."""

CFG = {
    "stale_after_s": 5.0,
    "offline_after_s": 15.0,
    "min_expected_frac": 0.05,
    "underperf_ratio": 0.85,
    "fault_ratio": 0.60,
    "window": 5,
}


def ratio(actuals, expecteds, ref_kw, cfg=CFG):
    """Compute smoothed performance ratio over the last `window` fresh readings."""
    n = int(cfg.get("window", 5))
    a = list(actuals)[-n:]
    e = list(expecteds)[-n:]
    if not a or not e or len(a) != len(e):
        return None
    me = sum(e) / len(e)
    if ref_kw is not None and me < cfg["min_expected_frac"] * ref_kw:
        return None
    if me <= 0:
        return None
    return (sum(a) / len(a)) / me


def classify(age_s, r_now, r_before_silence, q_last="good", flatline=False, cfg=CFG, hb_age_s=None):
    """Classify asset trust, status, cause, and operator diagnosis text.

    Returns (trust, status, cause, text).
    """
    if age_s > cfg["offline_after_s"]:
        trust = "OFFLINE"
    elif age_s > cfg["stale_after_s"]:
        trust = "STALE"
    else:
        trust = "LIVE"

    if trust == "LIVE":
        if q_last == "suspect" or flatline:
            return (
                "SUSPECT",
                "SUSPECT",
                "data",
                "Sensor appears stuck or quality is suspect. Verify on site.",
            )
        if r_now is None:
            return (
                trust,
                "IDLE",
                "none",
                "Expected output is near zero (night/idle).",
            )
        if r_now >= cfg["underperf_ratio"]:
            return trust, "HEALTHY", "none", "Output is in line with expected."
        if r_now >= cfg["fault_ratio"]:
            return trust, "UNDERPERFORMING", "plant", "Output is below expected — check plant."
        return (
            trust,
            "PLANT_FAULT",
            "plant",
            "Data is fresh but output is far below expected — send maintenance.",
        )

    # Silent meter: check gateway heartbeat if available
    if hb_age_s is not None and hb_age_s <= cfg["stale_after_s"]:
        return (
            trust,
            "PLANT_FAULT",
            "plant",
            f"Gateway heartbeat is alive, but meter stopped {age_s:.1f} s ago — send electrician.",
        )

    if r_before_silence is not None and r_before_silence < cfg["fault_ratio"]:
        status = "CANT_TELL" if hb_age_s is not None else "SUSPECT"
        return (
            trust,
            status,
            "ambiguous",
            "Data stopped while output was already low. Can't tell if plant tripped or link failed — confirm on site.",
        )
    return (
        trust,
        "LIKELY_COMMS",
        "comms",
        f"Data stopped {age_s:.1f} s ago while last readings were normal — call network team. Output unknown, not zero.",
    )


def estimate_range(expected_now, r_last, age_s=0.0):
    """Compute bounded unreported output estimate (lo, hi) that widens with silence duration."""
    if expected_now is None or r_last is None:
        return None
    extra = min(0.30, max(0.0, (age_s - 5.0) / 120.0) * 0.25)
    lo = expected_now * max(0.0, r_last - 0.20 - extra)
    hi = expected_now * min(1.10, r_last + 0.10 + extra * 0.5)
    return (lo, hi)
