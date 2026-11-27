"""C3: Solar data prep, inverter aggregation (dropping partial timestamps), and k fit on days 1-10."""
import json
import os
import pandas as pd


def load_plant(n: int, data_dir: str = "data"):
    gen_path = os.path.join(data_dir, f"Plant_{n}_Generation_Data.csv")
    wx_path = os.path.join(data_dir, f"Plant_{n}_Weather_Sensor_Data.csv")
    if not os.path.exists(gen_path) or not os.path.exists(wx_path):
        return None
    g = pd.read_csv(gen_path)
    w = pd.read_csv(wx_path)
    g["DATE_TIME"] = pd.to_datetime(g["DATE_TIME"], dayfirst=True, format="mixed")
    w["DATE_TIME"] = pd.to_datetime(w["DATE_TIME"], format="mixed")
    agg = (
        g.groupby("DATE_TIME")
        .agg(ac=("AC_POWER", "sum"), n_inv=("SOURCE_KEY", "nunique"))
        .reset_index()
    )
    max_inv = agg["n_inv"].max()
    agg = agg[agg["n_inv"] == max_inv].copy()  # partial timestamps = real telemetry gap
    merged = agg.merge(
        w[["DATE_TIME", "IRRADIATION", "MODULE_TEMPERATURE"]],
        on="DATE_TIME",
        how="inner",
    )
    return merged.sort_values("DATE_TIME").reset_index(drop=True)


def fit_all(data_dir: str = "data"):
    ref_map = {1: 3000.0, 2: 2000.0}
    out = {}
    for n in (1, 2):
        df = load_plant(n, data_dir)
        if df is None or df.empty:
            continue
        df["day"] = df["DATE_TIME"].dt.date
        days = sorted(df["day"].unique())
        train_days = days[:10]
        tr = df[df["day"].isin(train_days) & (df["IRRADIATION"] > 0.05)]
        x = tr["IRRADIATION"] * (1.0 - 0.004 * (tr["MODULE_TEMPERATURE"] - 25.0))
        k_raw = float((x * tr["ac"]).sum() / (x * x).sum())

        p99 = float(df["ac"].quantile(0.99))
        scale = float(ref_map[n] / p99) if p99 > 0 else 1.0
        k_rescaled = k_raw * scale

        te = df[~df["day"].isin(train_days) & (df["IRRADIATION"] > 0.05)]
        xe = te["IRRADIATION"] * (1.0 - 0.004 * (te["MODULE_TEMPERATURE"] - 25.0))
        pred = k_raw * xe
        valid = pred > 1.0
        mape = float((abs(te.loc[valid, "ac"] - pred.loc[valid]) / pred.loc[valid]).mean() * 100.0) if valid.any() else None

        out[f"plant{n}"] = {
            "k_raw": round(k_raw, 4),
            "scale": round(scale, 6),
            "k_rescaled": round(k_rescaled, 4),
            "p99_ac": round(p99, 2),
            "heldout_mape_pct": round(mape, 2) if mape is not None else None,
            "train_days": len(train_days),
            "heldout_days": len(days) - len(train_days),
            "rows": int(len(df)),
        }

    out_path = os.path.join(data_dir, "solar_fit.json")
    os.makedirs(data_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("Wrote", out_path, out)
    return out


if __name__ == "__main__":
    fit_all()
