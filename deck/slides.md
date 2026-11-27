# Plant or Pipe? — 8-Slide Pitch Deck Outline

## Slide 1: Problem
**Integrated Monitoring of Renewable Energy Generation from Multiple Sources**
- Solar, wind, hydro, and biomass sites often report into separate, disconnected vendor screens.
- When a screen shows `0 kW`, operators cannot tell whether the **plant failed** or the **communication link broke**.
- Sending a maintenance crew for a telecom outage (or vice versa) wastes time during peak demand.

## Slide 2: Core Insight ("Plant or Pipe?")
- **Normalize fairly:** Performance Ratio = `actual / expected` from an independent weather/plan feed (never raw kW across unlike sources).
- **Diagnose:** Fresh data far below expected = `PLANT_FAULT`. Silent telemetry while last readings were normal = `STALE` / `OFFLINE` (`LIKELY_COMMS`).
- **Never show missing data as zero:** Headline reads `Confirmed X kW + unreported Y to Z kW`.

## Slide 3: Live Demo & How It Works
- 5 sites, 6 assets on one dashboard (`1 s` refresh, 5-second readability):
  1. **Generating Now:** Confirmed total + bounded unreported estimate.
  2. **Is Anything Wrong?** Active alerts with hysteresis (3-in, 3-out).
  3. **Data Freshness:** Oldest data age and `STALE` / `OFFLINE` counts.
- Live pipe cut: hotspot off → `BENCH-01` buffers in RAM → `STALE` / `LIKELY_COMMS` → reconnect → backfilled with `0` duplicates.
- Live plant fault: load drop / `trip` → `PLANT_FAULT` → maintenance recommendation.

## Slide 4: Architecture
- **Edge / Gateways:** ESP32 + INA219 (`MEASURED`), Python simulators (`SIMULATED`), Kaggle solar replay (`REPLAYED`) with ring buffer (600 readings) & retry-until-200.
- **Core Server (FastAPI + SQLite WAL):** Idempotent `/ingest` on `(asset_id, boot_id, seq)`, `expected.py`, pure `diagnose.py`, `fleet.py`, `alerts.py`, `outlook.py`.
- **Dashboard:** Offline-ready HTML/JS + vendored Chart.js (`spanGaps: false`), hidden `?console=1` fault drawer.

## Slide 5: Data Honesty & Provenance
- Every number is tagged `MEASURED`, `REPLAYED`, or `SIMULATED` in the data model, UI, and docs.
- `BENCH-01` (USB power bank + 220 Ω resistors) proves real Wi-Fi outage buffering and real load-drop detection; it is **excluded from fleet kW totals** and never called a renewable plant.
- Demand and 6-hour outlook weather are explicitly labelled `SIMULATED` / `oracle weather, prototype stand-in`.

## Slide 6: Measured Results (From Our Own Runs)
- **Offline Solar Replay Evaluation (`eval/replay_eval.json`, tuned on days 1–10 only):**
  - `SOL-01` (24 held-out days, 2020-05-25 to 2020-06-17): **4.9% daylight MAPE**, `0` plant-fault minutes, `14` real dataset gap events caught without emitting zero.
  - `SOL-02` (5 held-out days, 2020-06-13 to 2020-06-17): **29.76% daylight MAPE**, `75` plant-fault minutes, `675` underperforming minutes (reflects genuine plant underperformance in the dataset).
- **Live Prototype Run (`docs/metrics.json`, local network, 10 injections per fault):**
  - Detection delay (`0` misses across 30 injections): `trip` median **2527.5 ms** (worst 3605 ms), `derate` median **1800.0 ms** (worst 2524 ms), `comms_cut` median **4931.0 ms** (worst 4985 ms).
  - Local-network ingest latency (1146 non-backfilled readings): median **9.5 ms**, p95 **29 ms**, worst **2998 ms**.
  - Data completeness: **100.0%** across all 6 assets; unknown shown as unknown: **100.0%**.
- **Automated Verification (`tests/test_core.py`):** 22/22 unit & integration tests passing.

## Slide 7: Impact & Target User
- **Target user [assumption]:** Control-room engineer at a multi-site renewable operator.
- **Value:** Cuts wrong-team dispatches by separating plant faults from telemetry/comms losses and surfacing firm vs. variable headroom against demand.
- **Scope:** Monitoring and decision support only — no automated dispatch or grid control.

## Slide 8: Limits & Scaling Path
- **Stated limits:** ESP32 uses NTP + monotonic `millis()` (RAM-only 10-min buffer; reboot mid-outage loses buffered data); latency measured on local network only; hydro/biomass/wind/demand are simulated.
- **Scaling path:** SQLite → time-series DB (e.g., TimescaleDB); HTTP batching → MQTT with TLS; weather stand-in → live NWP/Open-Meteo API.
