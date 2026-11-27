# Literature Foundation (Verified via OpenAlex)

This prototype's diagnostic design is grounded in peer-reviewed photovoltaic and wind SCADA monitoring literature:

1. **Weather-Corrected Performance Ratio** — Timothy Dierauf et al., NREL / USDOE (2013), DOI: `10.2172/1078057`.
   * *Relevance:* Standardizes normalizing PV actual power against irradiance and module cell temperature ($-0.004\text{ /}^\circ\text{C}$ typical crystalline-silicon coefficient) so thermal losses are separated from genuine plant faults. Used in `server/expected.py:solar_expected()` and `eval/fit_solar.py`.
2. **Online Fault Detection in PV Systems** — Radu Platon, Jacques Martel et al. (2015), *IEEE Transactions on Sustainable Energy*, DOI: `10.1109/tste.2015.2421447`.
   * *Relevance:* Compares measured AC power against modeled expected output in real time using statistical thresholds to flag operational faults without requiring invasive string-level hardware.
3. **Fault Detection and Diagnosis Based on C4.5 Decision Tree Algorithm for Grid Connected PV System** — Rabah Benkercha & Samir Moulahoum (2018), *Solar Energy*, DOI: `10.1016/j.solener.2018.07.089`.
   * *Relevance:* Demonstrates transparent rule/tree-based classification of PV fault states from irradiance, temperature, and electrical ratios.
4. **Condition Monitoring of Wind Turbines Based on Spatio-Temporal Fusion of SCADA Data** — Ziqian Kong, Baoping Tang et al. (2019), *Renewable Energy*, DOI: `10.1016/j.renene.2019.07.033`.
   * *Relevance:* Highlights SCADA data quality challenges, sensor/communication anomalies, and the importance of separating telemetry artifacts from mechanical/electrical turbine faults.

> **Scope note:** We do not claim formal compliance with IEC 61724-1 or any grid code; our temperature-corrected expected-output ratio is conceptually aligned with separating weather effects, communication loss, and plant faults.
