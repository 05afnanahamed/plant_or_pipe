"""Feature 1 test: restart mid-outage -> buffered readings survive, seq continues, 0 duplicates."""
import sys, os, time, shutil, threading, requests, uvicorn
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.mock_ingest import app
from gateway.sdk_persist import PersistentGateway
URL, D = "http://127.0.0.1:8766", "data/buffers_test"
shutil.rmtree(D, ignore_errors=True)
threading.Thread(target=uvicorn.Server(uvicorn.Config(app, port=8766, log_level="error")).run, daemon=True).start()
for _ in range(50):
    try: requests.get(URL + "/stats"); break
    except Exception: time.sleep(0.1)
stats = lambda: requests.get(URL + "/stats").json()
g1 = PersistentGateway("gw-ptest", URL, state_dir=D); g1.link_up = False
now = int(time.time() * 1000)
for i in range(30): g1.emit("T-1", float(i), "kW", "SIMULATED", ts=now - (35 - i) * 1000)
g1.flush(); del g1                                   # "crash" during the outage
g2 = PersistentGateway("gw-ptest", URL, state_dir=D)  # restart
assert len(g2.buf) == 30 and g2.seq["T-1"] == 30
g2.emit("T-1", 99.0, "kW", "SIMULATED"); g2.flush(); s = stats()
assert s["stored"] == 31 and s["backfilled"] == 30 and s["duplicates"] == 0, s
print("PASS restart-safe buffer:", s)
