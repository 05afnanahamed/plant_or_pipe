"""S4: Offline evaluation of diagnose.py on replayed solar data (days 11 to 34)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eval.fit_solar import load_plant
from server.alerts import AlertTracker
from server.diagnose import CFG, classify, ratio
from server.expected import solar_expected


def evaluate(data_dir: str = "data", out_path: str = "eval/replay_eval.json") -> dict:
    fit_path = os.path.join(data_dir, "solar_fit.json")
    if not os.path.exists(fit_path):
        raise FileNotFoundError(f"Missing {fit_path}. Run eval/fit_solar.py first.")
    with open(fit_path, "r", encoding="utf-8") as f:
        fit = json.load(f)

    ref_map = {1: 3000.0, 2: 2000.0}
    results = {
        "note": "Prototype offline evaluation. k and thresholds tuned on days 1-10 only; evaluated on held-out days 11+.",
        "plants": {},
    }

    for n in (1, 2):
        df = load_plant(n, data_dir)
        key = f"plant{n}"
        if df is None or df.empty or key not in fit:
            continue

        scale = float(fit[key]["scale"])
        k_rescaled = float(fit[key]["k_rescaled"])
        ref_kw = ref_map[n]

        df["day"] = df["DATE_TIME"].dt.date
        days = sorted(df["day"].unique())
        heldout_days = days[10:]
        te = df[df["day"].isin(heldout_days)].copy().reset_index(drop=True)
        if te.empty:
            continue

        tracker = AlertTracker(confirm_n=3)
        actuals, expecteds = [], []
        abs_pct_errors = []
        alert_steps = 0
        fault_steps = 0
        underperf_steps = 0
        comms_steps = 0
        r_last = None

        prev_ts = None
        for idx, row in te.iterrows():
            ts = row["DATE_TIME"]
            ac_kw = float(row["ac"]) * scale
            exp_kw = solar_expected(float(row["IRRADIATION"]), float(row["MODULE_TEMPERATURE"]), k_rescaled)

            # Check if there was a > 15 min gap (simulated comms/data gap)
            gap_min = (ts - prev_ts).total_seconds() / 60.0 if prev_ts is not None else 15.0
            prev_ts = ts

            actuals.append(ac_kw)
            expecteds.append(exp_kw)
            r_now = ratio(actuals, expecteds, ref_kw, CFG)

            if gap_min > 20.0:
                # Telemetry gap in dataset -> classify as stale/offline for 1 step
                trust, status, cause, _ = classify(10.0, r_now, r_last, cfg=CFG)
                comms_steps += 1
            else:
                trust, status, cause, _ = classify(1.0, r_now, r_last, cfg=CFG)
                if r_now is not None:
                    r_last = r_now

            if status == "PLANT_FAULT":
                fault_steps += 1
            elif status == "UNDERPERFORMING":
                underperf_steps += 1

            tracker.update(
                {
                    "asset_id": f"SOL-0{n}",
                    "name": f"Solar Park {'A' if n == 1 else 'B'}",
                    "site": f"Site {n}",
                    "status": status,
                    "cause": cause,
                    "ratio": r_now,
                    "expected_kw": exp_kw,
                    "last": {"value_kw": ac_kw},
                },
                idx * 900_000,
            )
            if tracker.active:
                alert_steps += 1

            if float(row["IRRADIATION"]) > 0.05 and exp_kw > 1.0:
                abs_pct_errors.append(abs(ac_kw - exp_kw) / exp_kw * 100.0)

        mape = sum(abs_pct_errors) / len(abs_pct_errors) if abs_pct_errors else None
        results["plants"][f"SOL-0{n}"] = {
            "heldout_day_start": str(heldout_days[0]),
            "heldout_day_end": str(heldout_days[-1]),
            "heldout_days": len(heldout_days),
            "rows_evaluated": int(len(te)),
            "daylight_mape_pct": round(mape, 2) if mape is not None else None,
            "alert_minutes": int(alert_steps * 15),
            "plant_fault_minutes": int(fault_steps * 15),
            "underperf_minutes": int(underperf_steps * 15),
            "dataset_gap_events": int(comms_steps),
        }

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("Wrote", out_path, json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    evaluate()
