"""A4: one command for all non-hardware assets.
   python gateway/run_all.py [--url http://localhost:8000] [--no-bench]
   --no-bench = ESP32 is live, so do NOT start the software BENCH-01 fallback."""
import sys, os, time, argparse, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gateway import sim_gateway

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8000")
ap.add_argument("--no-bench", action="store_true")
a = ap.parse_args()

sim_gateway.run(a.url, bench=not a.no_bench)
try:
    from gateway import replay_gateway      # Member C's file; assumed run(url)
    threading.Thread(target=replay_gateway.run, args=(a.url,), daemon=True).start()
    print("replay gateway started")
except ImportError:
    print("replay_gateway not found: solar skipped")
try:
    while True: time.sleep(1)
except KeyboardInterrupt:
    pass
