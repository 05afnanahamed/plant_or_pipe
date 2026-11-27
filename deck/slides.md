# AVISHKAAR Season 4 — Presentation Content (9-Slide Format)

> **Honesty & Scope Note:** All metrics below come strictly from `docs/metrics.json` and `eval/replay_eval.json`. Every data source is tagged `MEASURED`, `REPLAYED`, or `SIMULATED`. Monitoring and decision support only — no automated control or dispatch.

---

## Slide 01 / 09 — Title Slide
- **Event:** AVISHKAAR Season 4
- **Project Name:** **Plant or Pipe?** — *Integrated Monitoring of Renewable Energy Generation from Multiple Sources*
- **Tagline:** One screen for every renewable source that tells operators if a plant failed or just its data link did — never showing missing data as zero.
- **Team Name:** `[Insert Team Name]`

---

## Slide 02 / 09 — Problem Statement
- **Locked Problem Statement:** *Integrated Monitoring of Renewable Energy Generation from Multiple Sources*
  - Multi-source renewable plants (solar, wind, hydro, biomass) often report into disconnected vendor portals across locations.
  - When a screen shows `0 kW`, operators cannot tell whether the **plant failed** (needs a field maintenance crew) or the **communication link broke** (needs telecom/IT), delaying response during peak demand.
- **Target User & Impact [assumption]:**
  - **Target User:** Control-room engineers / O&M operators managing distributed multi-source renewable sites (no formal user study conducted; assumption stated).
  - **Operational Impact:** Eliminates blind zero-filling of missing telemetry, prevents misrouted field dispatches, and surfaces firm vs. variable generation gaps against demand.
- **Technical & Literature References:**
  - Dierauf et al. (NREL, 2013), *Weather-Corrected Performance Ratio*, DOI: `10.2172/1078057` (temperature-normalized PV baseline).
  - Platon et al. (IEEE TSTE, 2015), *Online Fault Detection in PV Systems*, DOI: `10.1109/tste.2015.2421447`.
  - Kong et al. (Renewable Energy, 2019), *Condition Monitoring of Wind Turbines Based on Spatio-Temporal Fusion of SCADA Data*, DOI: `10.1016/j.renene.2019.07.033`.

---

## Slide 03 / 09 — Competitor Analysis
- **Existing Solutions & Gaps:**
  - **OEM / Inverter Vendor Portals** (e.g., inverter/turbine-specific dashboards): Monitor only one technology per portal; cannot compare solar, wind, hydro, and biomass fairly on one screen.
  - **Traditional Industrial SCADA / Historians:** High licensing/deployment cost, complex Modbus/OPC-UA setup, and often display stale/disconnected telemetry as `0` or last-value hold without separating comms loss from plant trips.
  - **Manual Spreadsheet / Delayed Reporting:** Lacks 1-second freshness, automated backfill deduplication, or unified demand-gap visibility.
- **Our Position:** We do not claim nobody does comms-loss alarming; we offer a **low-cost, open, source-agnostic layer** that adds expected-output ratios across unlike sources, bounded unreported estimates, and plant-vs-pipe diagnosis on one screen.

---

## Slide 04 / 09 — Potential Solution (Plant or Pipe?)
- **How It Solves the Problem (4 Steps):**
  1. **Collect:** All 5 sites / 6 assets feed one common JSON envelope (`POST /ingest`) with `MEASURED`, `REPLAYED`, or `SIMULATED` tags.
  2. **Normalize Fairly:** Independent weather/plan feed (`expected.py`) computes **Performance Ratio** (`actual / expected`), never raw kW across unlike sources.
  3. **Diagnose (Plant vs. Pipe):**
     - Fresh data (`<= 5 s`) & ratio `< 0.60` $\rightarrow$ `PLANT_FAULT` (dispatch maintenance).
     - Silent data (`> 5 s` `STALE` / `> 15 s` `OFFLINE`) while last ratio `>= 0.60` $\rightarrow$ `LIKELY_COMMS` (check data link first).
     - Ambiguous or flatline/suspect sensor $\rightarrow$ `SUSPECT` (confirm on site).
  4. **Never Show Missing Data as Zero:** Silent assets are excluded from `confirmed_kw` and shown as a bounded `ESTIMATE, not measured` range; `/api/history` emits `null` (`spanGaps: false`).
- **USP:** Clear **Plant vs. Pipe** disambiguation + **idempotent edge ring-buffer backfill** (`0` duplicates on reconnect) + **100% honest data-tag provenance**.

---

## Slide 05 / 09 — Technical Details
- **Software Solution:**
  - **Stack:** Python 3.12, FastAPI, Uvicorn, SQLite (WAL mode, `PRIMARY KEY(asset_id, boot_id, seq)`), Vanilla HTML/CSS/JS + locally vendored Chart.js v4.
  - **Core Modules:** `server/expected.py` (solar temperature-corrected, wind cubic curve, hydro & biomass physics), `server/diagnose.py` (pure decision-table functions), `server/fleet.py` (1 s state builder, firm/variable split, demand gap), `server/alerts.py` (3-in/3-out hysteresis + recommendations), `server/outlook.py` (6-hour outlook, labelled `oracle weather, prototype stand-in`).
  - **Data Sources:** Kaggle *Solar Power Generation Data* (`SOL-01`/`SOL-02` `REPLAYED`, or `SIMULATED` fallback); deterministic physics models (`WIND-01`, `HYDRO-01`, `BIO-01`, Demand `SIMULATED`).
  - *(Insert screenshots of `http://localhost:8000/?console=1` and Mermaid diagram from `docs/architecture.md`.)*
- **Hardware Solution (`BENCH-01` Edge Node — `MEASURED`):**
  - **Modules:** ESP32 + Adafruit INA219 I2C current/voltage sensor (`GPIO21 SDA`, `GPIO22 SCL`, `3V3`, shared `GND`) + USB power bank into 8 × 220 Ω parallel load (~180 mA at 5 V, ~900 mW). *Explicitly labelled as a bench load, not a renewable plant, and excluded from fleet kW totals.*
  - **Firmware (`firmware/plant_or_pipe/plant_or_pipe.ino`):** 1 Hz sampling, NTP + monotonic `millis()` timestamps, 600-reading RAM ring buffer, HTTP batch `POST` with retry-until-200, green/red status LEDs, random `boot_id` per reset.
- **Measured Prototype Results (`docs/metrics.json` & `eval/replay_eval.json`):**
  - **Live Detection Delay (10 injections/fault, 0 misses):** `trip` median **2527.5 ms**; `derate` median **1800.0 ms**; `comms_cut` median **4931.0 ms**.
  - **Local-Network Latency (1146 readings):** median **9.5 ms**, p95 **29 ms**. **Completeness:** **100.0%** across all 6 assets; **Unknown shown as unknown:** **100.0%**.
  - **Offline Solar Eval (days 11+):** `SOL-01` **4.9% daylight MAPE** (`14` real dataset gaps caught without zero-filling); `SOL-02` **29.76% daylight MAPE** (reflects genuine underperformance in dataset).

---

## Slide 06 / 09 — Revenue Model & Go-To-Market
- **Deployment / Business Model (Open-Core / SaaS & Edge Kit):**
  - **Open-Source Core:** Lightweight monitoring & diagnostic layer for small/medium renewable operators and campus/microgrid testbeds.
  - **Managed Pro Tier (B2B SaaS):** Per-site monthly subscription for multi-site O&M operators needing hosted time-series storage, alert routing (SMS/email/Slack), and SLA reporting.
  - **Optional Edge Gateway Kit:** Pre-flashed low-cost ESP32/industrial gateway adapter for legacy plants lacking modern telemetry.
- **Go-To-Market Approach:**
  - Pilot with university microgrids and independent solar/wind O&M contractors (monitoring-only overlay that sits alongside existing inverters without touching grid control).

---

## Slide 07 / 09 — Future Plan & Milestones
- **01 — Field Pilot & Live Weather API:** Replace prototype weather stand-in with live NWP / Open-Meteo API feeds and validate on a real multi-inverter rooftop/campus site.
- **02 — Persistent Edge Storage & MQTT:** Upgrade RAM-only ring buffer to flash/SD persistence (surviving mid-outage reboots) and add MQTT + TLS transport alongside HTTP batching.
- **03 — Time-Series DB & Multi-Site Scaling:** Migrate SQLite to TimescaleDB / InfluxDB for 50+ sites and long-term kWh capacity-factor analytics.
- **04 — Operator User Study & Auditability:** Conduct control-room usability studies to refine thresholds, alert fatigue, and O&M ticketing integrations (still strictly monitoring & decision support).

---

## Slide 08 / 09 — Meet the Team
- **Member A:** `[Name]` — ECE (`[Year]`) | Edge firmware (ESP32 + INA219), Gateway SDK, Simulators, Metrics & Demo Video
- **Member B:** `[Name]` — ECE (`[Year]`) | Core FastAPI Server, SQLite Dedupe, Diagnostic Engine, Fleet Aggregation & Tests
- **Member C:** `[Name]` — ECE (`[Year]`) | 5-Second-Rule Dashboard, Kaggle Solar Replay & Fit, Provenance, Docs & Deck

---

## Slide 09 / 09 — Thank You!
- **Project:** **Plant or Pipe?** — *Monitoring and Decision Support Only*
- **GitHub Repository:** `https://github.com/05afnanahamed/plant_or_pipe`
- **Contact:** `[Team Email]` | `[Phone Number]`
