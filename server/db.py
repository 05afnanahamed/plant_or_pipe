"""SQLite WAL storage with idempotent deduplication on (asset_id, boot_id, seq)."""
import json
import os
import sqlite3
import threading
import time
from typing import Callable, Dict, List, Optional, Set


class ReadingsDB:
    def __init__(self, db_path: str = "data/readings.db"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS readings(
                asset_id TEXT,
                boot_id TEXT,
                seq INTEGER,
                ts_ms INTEGER,
                recv_ms INTEGER,
                value REAL,
                unit TEXT,
                tag TEXT,
                q TEXT,
                extra TEXT,
                backfilled INTEGER,
                PRIMARY KEY(asset_id, boot_id, seq)
            )"""
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_readings_asset_ts ON readings(asset_id, ts_ms)"
        )
        self.conn.commit()
        self.lock = threading.Lock()
        self.counters = {
            "received": 0,
            "duplicates_dropped": 0,
            "backfilled": 0,
            "unknown_asset": 0,
        }

    def store_batch(
        self,
        gateway_id: str,
        boot_id: str,
        readings: list,
        known_assets: Set[str],
        on_accept: Optional[Callable] = None,
    ) -> Dict[str, int]:
        now = int(time.time() * 1000)
        acc = dup = unk = bf_count = 0
        accepted_events = []

        with self.lock:
            for r in readings:
                aid = r.asset_id
                if aid not in known_assets:
                    unk += 1
                    continue
                ts = r.ts if r.ts > 0 else now
                # Clamp future timestamps so a skewed gateway clock cannot freeze an asset
                if ts > now + 5000:
                    ts = now
                q = r.q if r.ts > 0 else "suspect"
                bf = 1 if (now - ts) > 3000 else 0
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO readings VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        aid,
                        boot_id,
                        r.seq,
                        ts,
                        now,
                        r.value,
                        r.unit,
                        r.tag,
                        q,
                        json.dumps(r.extra or {}),
                        bf,
                    ),
                )
                if cur.rowcount:
                    acc += 1
                    if bf:
                        bf_count += 1
                    accepted_events.append((gateway_id, aid, r.seq, ts, now, r.value, r.unit, r.tag, q, r.extra or {}, bool(bf)))
                else:
                    dup += 1
            self.conn.commit()
            self.counters["received"] += acc
            self.counters["duplicates_dropped"] += dup
            self.counters["backfilled"] += bf_count
            self.counters["unknown_asset"] += unk

        if on_accept:
            for ev in accepted_events:
                on_accept(*ev)

        return {"accepted": acc, "duplicates": dup, "unknown_asset": unk}

    def query_history(self, asset_id: str, seconds: int = 600, now_ms: Optional[int] = None) -> List[dict]:
        """Return 1-second grid of values for asset_id. Missing seconds are None (null in JSON), NEVER 0."""
        end_ms = now_ms or int(time.time() * 1000)
        end_s = end_ms // 1000
        start_s = end_s - max(1, int(seconds)) + 1
        start_ms = start_s * 1000

        with self.lock:
            rows = self.conn.execute(
                "SELECT ts_ms, value FROM readings WHERE asset_id = ? AND ts_ms >= ? AND ts_ms <= ? ORDER BY ts_ms ASC",
                (asset_id, start_ms, end_ms),
            ).fetchall()

        buckets: Dict[int, float] = {}
        for ts_ms, val in rows:
            sec = int(ts_ms // 1000)
            buckets[sec] = float(val)

        series = []
        for s in range(start_s, end_s + 1):
            series.append({"ts": s * 1000, "value": buckets.get(s, None)})
        return series

    def total_rows(self) -> int:
        with self.lock:
            row = self.conn.execute("SELECT COUNT(*) FROM readings").fetchone()
            return int(row[0]) if row else 0

    def prune_old(self, max_age_ms: int = 3_600_000) -> int:
        """Delete readings older than max_age_ms to bound SQLite growth."""
        cutoff = int(time.time() * 1000) - max_age_ms
        with self.lock:
            cur = self.conn.execute("DELETE FROM readings WHERE recv_ms < ?", (cutoff,))
            self.conn.commit()
            return int(cur.rowcount or 0)
