# Data Provenance & Honesty Table

| Asset ID | Name in UI | Tag | Origin & Method | Reference Capacity | Firmness |
|---|---|---|---|---|---|
| `SOL-01` | Solar Park A | `REPLAYED` (or `SIMULATED` fallback if CSV absent) | Kaggle *Solar Power Generation Data* (Plant 1): inverter `AC_POWER` summed per 15-min timestamp; partial inverter timestamps dropped as real telemetry gaps; rescaled via `scale = 0.110635` (`p99 = 27116.21`, `k_rescaled = 3536.117`, fitted on days 1–10 only; held-out MAPE `4.9%`) | 3000 kW | variable |
| `SOL-02` | Solar Park B | `REPLAYED` (or `SIMULATED` fallback if CSV absent) | Kaggle *Solar Power Generation Data* (Plant 2): rescaled via `scale = 0.098068` (`p99 = 20393.98`, `k_rescaled = 2452.0491`, fitted on days 1–10 only; held-out MAPE `29.76%`) | 2000 kW | variable |
| `WIND-01` | Wind Farm (simulated) | `SIMULATED` | Deterministic cubic wind power curve (`v_in=3`, `v_rated=12`, `v_out=25 m/s`) | 2500 kW | variable |
| `HYDRO-01` | Mini-Hydro (simulated) | `SIMULATED` | `P = eta * rho * g * Q * H / 1000` (`Q=0.96 m³/s`, `H=100 m`, `eta=0.85`) | 800 kW | firm |
| `BIO-01` | Biomass Plant (simulated) | `SIMULATED` | `P = feed * CV * eta` (`0.5 kg/s * 15000 kJ/kg * 0.20`) | 1500 kW | firm |
| `BENCH-01` | Edge Node (bench source) | `MEASURED` (ESP32+INA219) / `SIMULATED` (fallback) | USB power bank into 220 Ω parallel resistor load. **Not a renewable plant.** Excluded from fleet kW total. | ~900 mW nominal | n/a |
| Demand | Fleet Demand | `SIMULATED` | Synthetic diurnal load curve peaking at 9000 kW | 9000 kW peak | n/a |

## Libraries & Tools Disclosed
- Backend: Python 3.12, FastAPI, Uvicorn, Pydantic, PyYAML, SQLite (WAL mode).
- Data & Testing: pandas, numpy, pytest, httpx, requests.
- Frontend: Vanilla HTML/CSS/JS, Chart.js v4.4.4 (vendored locally in `dashboard/vendor/chart.min.js`).
- AI-assisted development: Used for scaffolding and test generation; all code reviewed and verified against unit/integration tests.
