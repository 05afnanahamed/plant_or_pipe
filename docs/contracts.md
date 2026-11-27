# Frozen Interface Contracts (v1.0)

## 1. Shared Simulated Clock (`GET /api/clock`)
Simulated and replayed assets run on a compressed clock derived from wall-clock time:

```text
sim_time(ts_ms) = SIM_START + (ts_ms - T0_MS) / 1000 * SPEED
```

- `speed: 300` (5 simulated minutes per real second; 1 day in 4.8 real minutes).
- Wraps modulo `dataset_days` (34 days from `2020-05-15T00:00:00`).
- `BENCH-01` uses wall-clock time at 1 Hz (`clock: wall`).

## 2. Reading Envelope (`POST /ingest`)
```json
{
  "gateway_id": "gw-bench-01",
  "boot_id": "a3f9c1d2",
  "readings": [
    {
      "asset_id": "BENCH-01",
      "seq": 1042,
      "ts": 1767000123456,
      "value": 912.4,
      "unit": "mW",
      "tag": "MEASURED",
      "q": "good",
      "extra": {"v_V": 5.07, "i_mA": 179.9}
    }
  ]
}
```
- **Dedupe key:** `(asset_id, boot_id, seq)` via SQLite `PRIMARY KEY` and `INSERT OR IGNORE`.
- **Backfill detection:** `backfilled = (server_receive_ms - ts) > 3000`.
- **Unsynced clock:** If `ts == 0`, server substitutes `server_receive_ms` and sets `q = "suspect"`.
- Gateways retain batches in RAM until HTTP `200` is returned.

## 3. Null & Honesty Rule
- Missing or silent readings are `null` in `/api/history` and excluded from `fleet.confirmed_kw`.
- `0` is emitted and stored **only** when `0` was measured while the link was alive (`PLANT_FAULT`).
- Every source carries a `MEASURED`, `REPLAYED`, or `SIMULATED` tag.
