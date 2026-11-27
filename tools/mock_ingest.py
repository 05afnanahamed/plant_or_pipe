"""A1: mock ingest server (Section 5.2 envelope). Run:
   uvicorn tools.mock_ingest:app --host 0.0.0.0 --port 8000"""
import time
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()
seen = set()
stats = dict(stored=0, duplicates=0, backfilled=0)

class R(BaseModel):
    asset_id: str; seq: int; ts: int; value: float
    unit: str = "kW"; tag: str; q: str = "good"; extra: dict = {}

class Batch(BaseModel):
    gateway_id: str; boot_id: str; readings: list[R]

@app.post("/ingest")
def ingest(b: Batch):
    now = int(time.time() * 1000); acc = dup = 0
    for r in b.readings:
        k = (r.asset_id, b.boot_id, r.seq)
        if k in seen:
            dup += 1
        else:
            seen.add(k); acc += 1
            if r.ts and now - r.ts > 3000: stats["backfilled"] += 1
    stats["stored"] += acc; stats["duplicates"] += dup
    print(time.strftime("%X"), b.gateway_id, "accepted", acc, "dup", dup)
    return {"accepted": acc, "duplicates": dup, "unknown_asset": 0}

@app.get("/stats")
def get_stats(): return stats
