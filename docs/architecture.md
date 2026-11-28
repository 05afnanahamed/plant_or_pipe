# System Architecture — Plant or Pipe?

```mermaid
flowchart LR
  subgraph Edge["Edge & Gateways (1 Hz HTTP POST /ingest)"]
    ESP["ESP32 + INA219\n(MEASURED bench node)"]
    SIM["Sim Gateway\n(WIND-01, HYDRO-01, BIO-01)"]
    REP["Replay Gateway\n(SOL-01, SOL-02)"]
  end

  subgraph Core["Core Server (FastAPI + SQLite WAL)"]
    ING["POST /ingest\nDedupe: (asset_id, boot_id, seq)"]
    EXP["expected.py + weather_feed.py\nIndependent expected output"]
    DIAG["diagnose.py (Pure Functions)\nratio() + classify() + estimate_range()"]
    FLEET["fleet.py + alerts.py\nConfirmed + Unreported Range + 3-in/3-out Hysteresis"]
  end

  subgraph UI["Dashboard (Offline Chart.js)"]
    DASH["5-Second Rule UI\nHeadline Cards, Asset Table, Charts, Fault Console"]
  end

  ESP --> ING
  SIM --> ING
  REP --> ING
  ING --> FLEET
  EXP --> DIAG
  DIAG --> FLEET
  FLEET -->|"GET /api/state (1 Hz)"| DASH
```

## Key Design Decisions
1. **Monitoring & decision support only:** No remote control, dispatch, or switching. `/api/inject` is gated behind `ENABLE_FAULT_INJECTION=1`, and `/ingest`, `/api/heartbeat`, and `/api/commands` support shared-token auth via `INGEST_TOKEN`.
2. **Plant vs. Pipe with Heartbeat & `CANT_TELL`:** Gateways post `POST /api/heartbeat` separately from meter readings. Heartbeat alive + meter silent $\rightarrow$ `PLANT_FAULT` (`meter_dead`); heartbeat dead + prior normal output $\rightarrow$ `LIKELY_COMMS`; heartbeat dead + prior low output $\rightarrow$ `CANT_TELL` (confirm on site).
3. **Missing data is never zero:** `STALE` and `OFFLINE` assets are excluded from `confirmed_kw` and reported as a growing `ESTIMATE, not measured` range. `/api/history` emits `null` for missing seconds.
4. **Idempotent ingest:** Gateways buffer up to 600 readings in a ring buffer and only pop after HTTP `200`. Server deduplicates on `(asset_id, boot_id, seq)`.
5. **Fair cross-source comparison:** Assets are compared by temperature/weather-normalized **Performance Ratio** (`actual / expected`), never raw kW.
