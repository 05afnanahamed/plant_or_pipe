"""A2 acceptance: 60 buffered during cut -> 60 backfilled, 0 duplicates; re-post -> dedupe."""
import sys, os, time, threading, requests, uvicorn
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.mock_ingest import app
from gateway.sdk import Gateway

URL = "http://127.0.0.1:8765"
srv = uvicorn.Server(uvicorn.Config(app, port=8765, log_level="error"))
threading.Thread(target=srv.run, daemon=True).start()
for _ in range(50):
    try: requests.get(URL + "/stats"); break
    except Exception: time.sleep(0.1)
stats = lambda: requests.get(URL + "/stats").json()

gw = Gateway("gw-test", URL); gw.link_up = False
now = int(time.time() * 1000)
for i in range(60):
    gw.emit("TEST-01", 100.0 + i, "kW", "SIMULATED", ts=now - (64 - i) * 1000)
gw.flush(); assert stats()["stored"] == 0, "nothing may be sent while cut"
gw.link_up = True; gw.flush(); s = stats()
assert s["stored"] == 60 and s["backfilled"] == 60 and s["duplicates"] == 0 and not gw.buf, s
print("PASS cut/restore:", s)

gw.dup_test = True
for i in range(50): gw.emit("TEST-01", 1.0, "kW", "SIMULATED")
gw.flush(); s = stats()
assert s["duplicates"] == 50 and s["stored"] == 110, s
print("PASS dedupe:", s)
