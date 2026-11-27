# Plant or Pipe? — Integrated Monitoring of Renewable Energy Generation from Multiple Sources

> **Problem Statement (Verbatim):**
> Renewable energy generation from multiple sources, such as solar, wind, hydro, and biomass, is often monitored through separate and disconnected systems across different locations. The lack of centralized monitoring and integration makes it difficult to obtain real-time information about energy generation, compare the performance of different sources, identify operational issues, and assess overall energy availability. Fragmented data and delayed updates affect efficient energy management, resource allocation, and power-demand planning. These challenges highlight the need for an integrated monitoring platform that consolidates generation data from multiple renewable energy sources and provides real-time visibility into overall energy production and system performance.

## The Core Idea ("Plant or Pipe?")
When a monitoring screen shows `0 kW`, operators cannot tell whether the **plant** failed (send a maintenance crew) or the **communication pipe** broke (call the telecom/IT team).
**Plant or Pipe?** solves this on one screen:
1. **Fair Comparison:** Normalizes every source by its independent expected output (**Performance Ratio** = `actual / expected`), never raw kW.
2. **Plant vs. Pipe Diagnosis:** Fresh data far below expected = `PLANT_FAULT`. Silent telemetry while last readings were normal = `STALE` / `OFFLINE` (`LIKELY_COMMS`).
3. **Never Show Missing Data as Zero:** Silent assets are excluded from `confirmed_kw` and shown as a bounded `ESTIMATE, not measured` range. Time-series gaps emit `null`.
4. **Resilient Edge-to-Core Ingest:** Gateways buffer during outages and backfill on reconnect with idempotent deduplication on `(asset_id, boot_id, seq)`.

## Quick Start (Two Terminals)
```bash
git clone https://github.com/05afnanahamed/plant_or_pipe.git
cd plant_or_pipe
pip install -r requirements.txt
```
**Terminal 1 (Core Server):**
```bash
# Optional: set ENABLE_FAULT_INJECTION=1 to enable the ?console=1 fault drawer
# Optional: set INGEST_TOKEN=<secret> to require X-Ingest-Token on POST /ingest
ENABLE_FAULT_INJECTION=1 uvicorn server.main:app --host 0.0.0.0 --port 8000
```
**Terminal 2 (Gateways):**
```bash
python gateway/run_all.py
```
Open `http://localhost:8000` (or `http://localhost:8000/?console=1` with `ENABLE_FAULT_INJECTION=1`).

## Solar Dataset Setup (Optional)
Raw Kaggle CSVs are gitignored. Without them, `SOL-01` and `SOL-02` run in `SIMULATED` clear-sky fallback mode (honestly tagged `SIMULATED`).
To replay real solar data (`REPLAYED`):
1. Download *Solar Power Generation Data* from Kaggle (`Plant_1_Generation_Data.csv`, `Plant_1_Weather_Sensor_Data.csv`, and optionally Plant 2) into `data/`.
2. Run `python eval/fit_solar.py` to generate `data/solar_fit.json`.

## Running Tests
```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

## Honesty, Limits & Disclosures
- **Monitoring & decision support only:** This platform never dispatches, switches, or controls equipment. `/api/inject` is disabled by default unless `ENABLE_FAULT_INJECTION=1`.
- **Data tags:** Every metric carries `MEASURED` (ESP32+INA219 bench load), `REPLAYED` (Kaggle Solar dataset), or `SIMULATED` (physics/shape models).
- **Bench node disclaimer:** `BENCH-01` measures a USB power bank + resistor load to prove real Wi-Fi outage buffering and real load-drop detection. It is excluded from fleet kW totals.
- See [docs/provenance.md](docs/provenance.md), [docs/architecture.md](docs/architecture.md), [docs/api.md](docs/api.md), and [docs/research.md](docs/research.md).
