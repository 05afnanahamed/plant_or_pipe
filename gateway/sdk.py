"""A2: Gateway SDK. Ring buffer, boot_id, per-asset seq, delete only after 200."""
import os, time, uuid, requests
from collections import deque
from itertools import islice

class Gateway:
    def __init__(self, gateway_id, url, ring=600, batch=50):
        self.id, self.url, self.batch = gateway_id, url.rstrip("/"), batch
        self.boot_id = uuid.uuid4().hex[:8]
        self.buf = deque(maxlen=ring)
        self.seq = {}
        self.link_up = True
        self.dup_test = False      # resend each batch once to prove dedupe
        self.token = os.environ.get("INGEST_TOKEN", "")

    def emit(self, asset_id, value, unit, tag, q="good", extra=None, ts=None):
        s = self.seq.get(asset_id, 0); self.seq[asset_id] = s + 1
        self.buf.append(dict(asset_id=asset_id, seq=s,
                             ts=ts or int(time.time() * 1000), value=value,
                             unit=unit, tag=tag, q=q, extra=extra or {}))

    def flush(self):
        """Send oldest-first in batches. Returns True if buffer fully drained."""
        headers = {"X-Ingest-Token": self.token} if self.token else {}
        while self.link_up and self.buf:
            chunk = list(islice(self.buf, self.batch))
            body = dict(gateway_id=self.id, boot_id=self.boot_id, readings=chunk)
            try:
                r = requests.post(self.url + "/ingest", json=body, headers=headers, timeout=2)
                if r.status_code != 200: return False
                if self.dup_test:
                    requests.post(self.url + "/ingest", json=body, headers=headers, timeout=2)
            except requests.RequestException:
                return False            # keep buffer, retry next tick
            for _ in chunk: self.buf.popleft()   # delete only after a 200
        return not self.buf

    def clock(self):
        return requests.get(self.url + "/api/clock", timeout=2).json()

    def commands(self):
        headers = {"X-Ingest-Token": self.token} if self.token else {}
        try:
            j = requests.get(self.url + "/api/commands",
                             params={"gateway_id": self.id}, headers=headers, timeout=2).json()
        except Exception:
            return []
        return j.get("commands", []) if isinstance(j, dict) else j

    def heartbeat(self, asset_id):
        if not self.link_up:
            return
        headers = {"X-Ingest-Token": self.token} if self.token else {}
        try:
            requests.post(self.url + "/api/heartbeat", json={"gateway_id": self.id, "asset_id": asset_id, "ts": int(time.time() * 1000)}, headers=headers, timeout=1)
        except Exception:
            pass
