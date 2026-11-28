"""A3: simulated wind, hydro, biomass (+ software BENCH-01 fallback).
One Gateway per asset so comms_cut hits only that asset."""
import time, random, threading, requests
from datetime import datetime
from server.expected import wind_expected, wind_speed, hydro_expected, biomass_expected
from gateway.sdk import Gateway

class SimClock:
    def __init__(self, c):
        self.t0, self.speed = c["t0_ms"], c["speed"]
        ds = datetime.fromisoformat(c["dataset_start"]); ss = datetime.fromisoformat(c["sim_start"])
        self.off = (ss - ds).total_seconds(); self.span = c["dataset_days"] * 86400
    def hour(self, ts_ms):
        s = (self.off + (ts_ms - self.t0) / 1000 * self.speed) % self.span
        return (s % 86400) / 3600

def expected(a, clk, ts):
    t = a["type"]
    if t == "wind":    return wind_expected(wind_speed(clk.hour(ts), (ts - clk.t0) / 1000), a["ref_kw"])
    if t == "hydro":   return hydro_expected(a["q_plan_m3s"], a["head_m"], a["eta"])
    if t == "biomass": return biomass_expected(a["feed_kg_s"], a["cv_kj_kg"], a["eta"])
    if t == "bench":   return a.get("nominal_mw") or 900.0

class SimAsset:
    def __init__(self, a, url, clk):
        self.a, self.clk = a, clk
        self.gw = Gateway("gw-" + a["id"].lower(), url)
        self.fault, self.last = "clear", 0.0
        self.bench = a["type"] == "bench"

    def apply(self, cmd):
        if cmd == "comms_cut": self.gw.link_up = False
        elif cmd == "comms_restore": self.gw.link_up = True
        elif cmd == "clear": self.fault = "clear"; self.gw.link_up = True
        elif cmd in ("trip", "derate", "stuck", "meter_dead"): self.fault = cmd

    def tick(self):
        for c in self.gw.commands(): self.apply(c.get("cmd") or c.get("fault"))
        if self.fault == "meter_dead":
            self.gw.heartbeat(self.a["id"])
            return
        ts = int(time.time() * 1000)
        e = expected(self.a, self.clk, ts)
        if self.fault == "stuck":
            v = self.last                       # repeat last value, q stays good
        else:
            v = e * random.uniform(0.97, 1.03) * {"trip": 0.0, "derate": 0.5}.get(self.fault, 1.0)
            self.last = v
        self.gw.emit(self.a["id"], round(v, 3), "mW" if self.bench else "kW",
                     "SIMULATED" if self.bench else self.a["tag"])   # fallback bench is never MEASURED
        self.gw.flush()
        self.gw.heartbeat(self.a["id"])

    def loop(self):
        nxt = time.time()
        while True:
            try: self.tick()
            except Exception as ex: print(self.a["id"], "tick error:", ex)
            nxt += 1; time.sleep(max(0, nxt - time.time()))

def run(url, bench=True):
    url = url.rstrip("/")
    clk = SimClock(requests.get(url + "/api/clock", timeout=3).json())
    j = requests.get(url + "/api/assets", timeout=3).json()
    assets = j.get("assets", j) if isinstance(j, dict) else j
    kinds = ("wind", "hydro", "biomass") + (("bench",) if bench else ())
    threads = []
    for a in assets:
        if a["type"] in kinds:
            t = threading.Thread(target=SimAsset(a, url, clk).loop, daemon=True)
            t.start(); threads.append(t); print("sim started:", a["id"])
    return threads
