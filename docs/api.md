# API Reference (`server/main.py`)

| Method + Path | Purpose | Example |
|---|---|---|
| `POST /ingest` | Receive reading batches, dedupe on `(asset_id, boot_id, seq)`, store in SQLite WAL | `curl -X POST http://localhost:8000/ingest -H "Content-Type: application/json" -d '{"gateway_id":"gw-test","boot_id":"b1","readings":[{"asset_id":"HYDRO-01","seq":0,"ts":1767000123456,"value":800.0,"unit":"kW","tag":"SIMULATED","q":"good"}]}'` |
| `GET /api/clock` | Shared compressed simulation clock parameters | `curl http://localhost:8000/api/clock` |
| `GET /api/assets` | Asset registry from `server/registry.yaml` | `curl http://localhost:8000/api/assets` |
| `GET /api/state` | Full dashboard state (fleet totals, asset diagnoses, bench card, alerts, recommendations, ingest counters) | `curl http://localhost:8000/api/state` |
| `GET /api/history` | 1-second grid time series (`null` for missing seconds, never `0`) | `curl "http://localhost:8000/api/history?asset_id=WIND-01&seconds=60"` |
| `POST /api/inject` | Queue a fault command (`trip`, `derate`, `stuck`, `comms_cut`, `comms_restore`, `clear`) | `curl -X POST http://localhost:8000/api/inject -H "Content-Type: application/json" -d '{"asset_id":"WIND-01","fault":"comms_cut"}'` |
| `GET /api/commands` | Gateway command poll endpoint | `curl "http://localhost:8000/api/commands?gateway_id=gw-wind-01"` |
| `GET /api/metrics` | Prototype latency, completeness, dedupe, and unknown-as-unknown counters | `curl http://localhost:8000/api/metrics` |
| `GET /` | Static dashboard (`dashboard/index.html`) | Open `http://localhost:8000` |
