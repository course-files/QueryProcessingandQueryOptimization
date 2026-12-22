"""Shared helpers for the two incident drills (Case 7 and Case 8). Standard library plus psycopg only."""
import json
import os
import queue
import random
import sys
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from db import connect          # noqa: E402  (reads .env; there is no default password)

RESULTS = os.path.join(ROOT, "cases", "results")


def session(conn):
    """Settings that make a drill repeatable: no parallel workers, no JIT."""
    conn.execute("SET max_parallel_workers_per_gather = 0")
    conn.execute("SET jit = off")
    return conn


def percentile(values, p):
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def require_soko(conn):
    n = conn.execute("SELECT to_regclass('soko.orders') IS NOT NULL").fetchone()[0]
    if not n:
        sys.exit("The Soko database from Lab A, Part 0 is missing. Complete Lab A, Steps 0.3 first.")


class Pool:
    """A fixed number of database connections that every user of the database must share."""

    def __init__(self, size):
        self.size = size
        self._q = queue.Queue()
        self._lock = threading.Lock()
        self.in_use = 0
        self.conns = []
        for _ in range(size):
            c = session(connect())
            self.conns.append(c)
            self._q.put(c)

    def get(self, timeout):
        c = self._q.get(timeout=timeout)         # raises queue.Empty when the wait is too long
        with self._lock:
            self.in_use += 1
        return c

    def put(self, c):
        with self._lock:
            self.in_use -= 1
        self._q.put(c)

    def close(self):
        for c in self.conns:
            try:
                c.close()
            except Exception:
                pass


class Recorder:
    """Thread-safe list of finished requests: (seconds since start, kind, ok, latency in ms)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.rows = []
        self.t0 = time.monotonic()

    def reset_clock(self):
        self.t0 = time.monotonic()

    def add(self, kind, ok, latency_ms):
        with self._lock:
            self.rows.append((time.monotonic() - self.t0, kind, ok, latency_ms))

    def window(self, lo, hi, kinds=None):
        with self._lock:
            rows = list(self.rows)
        return [r for r in rows if lo <= r[0] < hi and (kinds is None or r[1] in kinds)]

    def recent_p95(self, seconds, kinds=None):
        now = time.monotonic() - self.t0
        rows = self.window(now - seconds, now + 1, kinds)
        lat = [r[3] for r in rows if r[2]]
        return percentile(lat, 95) if len(lat) >= 5 else float("nan")


def summarise(rows):
    """Counts and percentiles of a list of recorder rows."""
    ok = [r[3] for r in rows if r[2]]
    n = len(rows)
    failed = n - len(ok)
    return {
        "requests": n,
        "failed": failed,
        "failed_pct": round(100.0 * failed / n, 1) if n else 0.0,
        "p50_ms": round(percentile(ok, 50), 1) if ok else None,
        "p95_ms": round(percentile(ok, 95), 1) if ok else None,
        "p99_ms": round(percentile(ok, 99), 1) if ok else None,
    }


class OpenLoop:
    """
    Sends requests at a given rate whatever the speed of the database, like real users do.
    A request that has waited longer than `timeout_s` is counted as failed and is not run (the client has given up).
    """

    def __init__(self, pool, recorder, make_request, run_request, workers, timeout_s, seed=1):
        self.pool, self.rec = pool, recorder
        self.make_request, self.run_request = make_request, run_request
        self.timeout = timeout_s
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.rate = 1.0
        self.rng = random.Random(seed)
        self.threads = [threading.Thread(target=self._worker, daemon=True) for _ in range(workers)]
        self.gen = threading.Thread(target=self._generate, daemon=True)

    def start(self):
        for t in self.threads:
            t.start()
        self.gen.start()

    def finish(self):
        self.stop.set()
        self.gen.join(timeout=5)
        for _ in self.threads:
            self.q.put(None)
        for t in self.threads:
            t.join(timeout=15)

    def _generate(self):
        nxt = time.monotonic()
        while not self.stop.is_set():
            nxt += self.rng.expovariate(max(self.rate, 0.1))
            delay = nxt - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            elif delay < -1.0:
                nxt = time.monotonic()                  # the generator itself fell behind: do not burst
            self.q.put((time.monotonic(), self.make_request(self.rng)))

    def _worker(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            arrived, (kind, sql, params) = item
            waited = time.monotonic() - arrived
            if waited > self.timeout:
                self.rec.add(kind, False, waited * 1000.0)       # gave up in the queue
                continue
            try:
                conn = self.pool.get(timeout=max(self.timeout - waited, 0.001))
            except queue.Empty:
                self.rec.add(kind, False, (time.monotonic() - arrived) * 1000.0)
                continue
            try:
                self.run_request(conn, sql, params)
                done = (time.monotonic() - arrived)
                self.rec.add(kind, done <= self.timeout, done * 1000.0)
            except Exception:
                self.rec.add(kind, False, (time.monotonic() - arrived) * 1000.0)
            finally:
                self.pool.put(conn)


def run_sql(conn, sql, params):
    cur = conn.execute(sql, params)
    if cur.description:
        cur.fetchall()


def write_json(name, obj):
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2)
    return path


def timeline(rows, kinds_groups, seconds):
    """Per-second table for the chart and the CSV: counts and p95 for each named group of kinds."""
    out = []
    for s in range(int(seconds)):
        line = {"t": s}
        for name, kinds in kinds_groups.items():
            part = [r for r in rows if s <= r[0] < s + 1 and r[1] in kinds]
            ok = [r[3] for r in part if r[2]]
            line[name + "_ok"] = len(ok)
            line[name + "_failed"] = len(part) - len(ok)
            line[name + "_p95_ms"] = round(percentile(ok, 95), 1) if len(ok) >= 3 else ""
        out.append(line)
    return out


def write_csv(name, lines):
    import csv
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, name)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=list(lines[0].keys()))
        w.writeheader()
        w.writerows(lines)
    return path
