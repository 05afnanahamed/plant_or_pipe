"""Pure diagnostic functions implementing Section 6.3 decision table (no I/O)."""

CFG = {
    "stale_after_s": 5.0,
    "offline_after_s": 15.0,
    "min_expected_frac": 0.05,
    "underperf_ratio": 0.85,
    "fault_ratio": 0.60,
    "window": 5,
}


def ratio(actuals, expecteds, ref_kw, cfg=CFG):
    """Compute smoothed performance ratio over the last `window` fresh readings.

    Returns None when mean expected < min_expected_frac * ref_kw (e.g. solar at night).
    """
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


def classify(age_s, r_now, r_before_silence, q_last="good", flatline=False, cfg=CFG):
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
                "Reading quality is doubtful. Verify on site or with a second source.",
            )
        if r_now is None:
            return (
                trust,
                "IDLE",
                "none",
                "Expected output is near zero (for example night).",
            )
        if r_now >= cfg["underperf_ratio"]:
            return trust, "HEALTHY", "none", "Output is in line with expected."
        if r_now >= cfg["fault_ratio"]:
            return trust, "UNDERPERFORMING", "plant", "Output is below expected."
        return (
            trust,
            "PLANT_FAULT",
            "plant",
            "Data is fresh but output is far below expected. Likely a plant problem.",
        )

    if r_before_silence is not None and r_before_silence < cfg["fault_ratio"]:
        return (
            trust,
            "SUSPECT",
            "ambiguous",
            "Data stopped while output was already low. Could be a trip or a link loss. Confirm on site.",
        )
    return (
        trust,
        "LIKELY_COMMS",
        "comms",
        f"Data stopped {age_s:.1f} s ago while the last readings were normal. "
        "Likely a communication problem, not a plant trip. Output unknown, not zero.",
    )


def estimate_range(expected_now, r_last):
    """Compute bounded unreported output estimate (lo, hi) when telemetry is silent."""
    if expected_now is None or r_last is None:
        return None
    lo = expected_now * max(0.0, r_last - 0.20)
    hi = expected_now * min(1.05, r_last + 0.10)
    return (lo, hi)
