"""A7: python tools/run_metrics.py [--url ...] [--n 10] [--normal-minutes 30]
Injects each fault n times, measures detection delay, writes docs/metrics.json."""
import time, json, argparse, statistics as st, requests, os

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8000")
ap.add_argument("--n", type=int, default=10)
ap.add_argument("--normal-minutes", type=float, default=0)
ap.add_argument("--out", default="docs/metrics.json")
a = ap.parse_args(); U = a.url.rstrip("/")

# fault -> (asset, statuses that count as detected). Always-nonzero expected assets only.
PLAN = {"trip": ("BIO-01", {"PLANT_FAULT"}),
        "derate": ("HYDRO-01", {"PLANT_FAULT", "UNDERPERFORMING"}),
        "comms_cut": ("HYDRO-01", {"LIKELY_COMMS"})}

state = lambda: requests.get(U + "/api/state", timeout=3).json()
def asset(s, aid): return next(x for x in s["assets"] if x["asset_id"] == aid)
def inject(aid, f): requests.post(U + "/api/inject", json={"asset_id": aid, "fault": f}, timeout=3)

def wait_healthy(aid, timeout=60):
    t = time.time()
    while time.time() - t < timeout:
        if asset(state(), aid)["status"] == "HEALTHY": return True
        time.sleep(0.5)
    return False

result = {"server_url": U, "note": "local network, prototype runs", "detection_delay": {}}
for f, (aid, ok) in PLAN.items():
    delays, misses = [], 0
    for i in range(a.n):
        wait_healthy(aid)
        t0 = int(time.time() * 1000); inject(aid, f); hit = None
        while time.time() * 1000 - t0 < 40000:
            s = state()
            alert = any(x["asset_id"] == aid and x["ts"] >= t0 for x in s.get("alerts", []))
            if alert or asset(s, aid)["status"] in ok:
                hit = time.time() * 1000 - t0; break
            time.sleep(0.2)
        if hit is None: misses += 1
        else: delays.append(round(hit))
        inject(aid, "comms_restore" if f == "comms_cut" else "clear"); inject(aid, "clear")
        print(f, i + 1, "delay_ms:", hit)
    result["detection_delay"][f] = dict(asset=aid, n=a.n, misses=misses, delays_ms=delays,
        median_ms=st.median(delays) if delays else None, worst_ms=max(delays) if delays else None)

if a.normal_minutes:
    ids0 = {x["id"] for x in state().get("alerts", [])}
    time.sleep(a.normal_minutes * 60)
    new = [x for x in state().get("alerts", []) if x["id"] not in ids0]
    result["false_alarms_normal_run"] = dict(minutes=a.normal_minutes, count=len(new))

try: result["server_metrics"] = requests.get(U + "/api/metrics", timeout=3).json()
except Exception as e: result["server_metrics"] = f"unavailable: {e}"
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(result, open(a.out, "w"), indent=2); print("wrote", a.out)
