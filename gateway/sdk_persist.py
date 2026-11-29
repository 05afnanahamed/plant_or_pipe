"""Feature 1: disk-backed buffer. A gateway restart keeps buffered readings, boot_id and seq."""
import json, os
from gateway.sdk import Gateway

class PersistentGateway(Gateway):
    def __init__(self, gateway_id, url, state_dir="data/buffers", **kw):
        super().__init__(gateway_id, url, **kw)
        os.makedirs(state_dir, exist_ok=True)
        self.path = os.path.join(state_dir, gateway_id + ".json")
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f: s = json.load(f)
            self.boot_id, self.seq = s["boot_id"], s["seq"]   # resume: no seq collisions
            self.buf.extend(s["buf"])
        except (OSError, ValueError, KeyError):
            pass

    def _save(self):
        if not self.buf:
            try: os.remove(self.path)
            except OSError: pass
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(boot_id=self.boot_id, seq=self.seq, buf=list(self.buf)), f)
        os.replace(tmp, self.path)                          # atomic write

    def flush(self):
        ok = super().flush()
        self._save()
        return ok
