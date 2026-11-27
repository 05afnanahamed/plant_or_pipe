# Solar Dataset Directory

`Plant_1_Generation_Data.csv`, `Plant_1_Weather_Sensor_Data.csv`, `Plant_2_Generation_Data.csv`, and `Plant_2_Weather_Sensor_Data.csv` are excluded from git (`data/*.csv` in `.gitignore`).

Download the **Solar Power Generation Data** dataset from Kaggle (or place the four CSV files in this directory), then run:

```bash
python eval/fit_solar.py
python eval/eval_replay.py
```

`data/solar_fit.json` is committed so the server and replay gateway have the fitted `k` and `scale` constants. If the CSVs are absent, `WeatherFeed` and `replay_gateway.py` fall back to a deterministic clear-sky curve tagged `SIMULATED`.
