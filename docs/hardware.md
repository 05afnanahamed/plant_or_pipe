# Hardware: BENCH-01 edge node

**Tag: MEASURED (bench source, not a renewable plant).** It is excluded from the fleet kW total. It exists to prove two behaviours with real physics: a real network cut with buffered backfill, and a real load drop with the link alive.

## Parts
| Part | Notes |
|---|---|
| ESP32 Dev Module | Arduino IDE board "ESP32 Dev Module", powered from laptop USB |
| INA219 current/voltage sensor | Header soldered, I2C address 0x40, Adafruit_INA219 library |
| USB power bank | Supplies the load (about 4.9 V under load) |
| Resistor load | 10 resistors in parallel: 4 x 100 ohm, 2 x 330 ohm, 4 x 10 kohm (marked values) |
| Status LEDs | Green on GPIO25 (Wi-Fi connected), red on GPIO26 (buffer backlog) |

## Wiring
| From | To |
|---|---|
| ESP32 3V3 | INA219 VCC |
| ESP32 GND | INA219 GND and power bank GND (shared ground only) |
| ESP32 GPIO21 | INA219 SDA |
| ESP32 GPIO22 | INA219 SCL |
| Power bank 5V (+) | INA219 VIN+ |
| INA219 VIN- | Resistor bundle, then to power bank GND |

The power bank 5 V is never connected to any ESP32 pin.

## Firmware behaviour (`firmware/plant_or_pipe/plant_or_pipe.ino`)
- Reads the INA219 at 1 Hz (`setCalibration_16V_400mA`, so readings above 400 mA are clipped).
- Power in mW = bus voltage (V) x current (mA).
- RAM ring buffer of 600 readings (about 10 minutes at 1 Hz). Batches of 50 are posted over plain HTTP; a reading is deleted only after the server answers 200.
- Dedupe key is (asset_id, boot_id, seq). A random boot_id is created at every boot.
- Time comes from NTP at boot, then a monotonic counter. Timestamps created during an outage are reconstructed; this is a limitation. If NTP never succeeds, ts = 0 and the server uses receive time.

## Calibration (measured)
| Quantity | Value |
|---|---|
| Bus voltage | about 4.86 V |
| Current | about 257 mA |
| Power, median of one 16-reading window | about 1249 mW |
| `nominal_mw` in `server/registry.yaml` | **1250** |
| Effective load resistance | about 19 ohm (4.86 V / 0.257 A); differs from the marked-value estimate, so we use the measured nominal |

The server compares measured power with this nominal. Ratio near 1.0 means HEALTHY.

## Demonstrated behaviours
| Test | How | Result |
|---|---|---|
| Plant fault | Power bank unplugged, ESP32 still online | Fresh data, 0 mW, status PLANT_FAULT (screenshots `04_plant_fault`, `04b_bench_fault`) |
| Pipe fault | Windows firewall rule blocks the ESP32's IP on port 8000 | Asset goes STALE/OFFLINE, "likely comms", unknown shown instead of 0 (`05_pipe_fault`) |
| Backfill | Firewall rule removed | ESP32 sends buffered readings, server drops resent duplicates (`06_backfill`) |
| SDK unit test (software) | `python tools/test_sdk.py` | 60 buffered, 60 backfilled, 0 duplicates; 50 re-posted, 50 dropped |

## Limitations
- Buffer is RAM only and holds about 10 minutes. A longer outage or a reboot loses older readings.
- Plain HTTP on a local network (phone hotspot). Latency is local-network only.
- ESP32 has no real-time clock; outage timestamps are reconstructed.
- The INA219 setup was checked against the Serial Monitor only; no multimeter cross-check is recorded here.
- The load is a bench resistor bundle, not a generation source.

## Software fallback
If the ESP32 is unavailable, `python gateway/run_all.py` (without `--no-bench`) starts a software BENCH-01 tagged SIMULATED. It is never labelled MEASURED.
