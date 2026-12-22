#!/usr/bin/env python3
"""
case8_migration_vs_workload.py - Case 8 drill: an online migration that is safe at 03:00 and harmful at the weekly peak.

    python cases/case8_migration_vs_workload.py                  all three modes (about 4 minutes)
    python cases/case8_migration_vs_workload.py --modes adaptive
    python cases/case8_migration_vs_workload.py --work 150 --pool 8 --duration 45

What it does. A copy of soko.orders (schema case8) is migrated online: a new column is back-filled in batches while a
simulated customer workload runs. The workload follows a day-like profile: quiet, then a ramp, then the peak.
The migration and the workload SHARE one pool of database connections, which is the resource that GitHub's report names
as saturated. The three modes differ only in how the migration behaves:

    unthrottled   4 parallel workers, large batches, no pauses
    fixed         1 worker, smaller batches, a fixed pause after every batch (a fixed rate limit)
    adaptive      1 to 4 workers; the number of workers follows the live latency of the customer workload
                  (additive increase, halving on a breach, and a circuit breaker that stops the migration)

Limits to keep in mind: this is a model on one small server, not GitHub's system. The back-fill is made CPU-heavy on purpose
(--work) so that it lasts about as long as the traffic profile; a real back-fill on a very large table lasts hours.
Run each mode more than once before you draw a conclusion: the numbers move a little from run to run.
"""
import argparse
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (OpenLoop, Pool, Recorder, RESULTS, connect, percentile, require_soko, run_sql, session,   # noqa: E402
                     summarise, timeline, write_csv, write_json)

FG = {"read", "list", "write"}
BACKFILL = ("UPDATE case8.orders SET amount_cents = (total_amount * 100)::bigint, "
            "row_digest = md5(repeat(status || delivery_town || order_id::text, %s)) "
            "WHERE order_id >= %s AND order_id < %s AND amount_cents IS NULL")


def fresh_table(conn):
    conn.execute("DROP SCHEMA IF EXISTS case8 CASCADE")
    conn.execute("CREATE SCHEMA case8")
    conn.execute("CREATE TABLE case8.orders AS SELECT *, NULL::bigint AS amount_cents, NULL::text AS row_digest FROM soko.orders")
    conn.execute("ALTER TABLE case8.orders ADD PRIMARY KEY (order_id)")
    conn.execute("CREATE INDEX ON case8.orders (customer_id) INCLUDE (order_date, status)")
    conn.execute("VACUUM ANALYZE case8.orders")
    lo, hi = conn.execute("SELECT min(order_id), max(order_id) FROM case8.orders").fetchone()
    return lo, hi


HOLD_S = 0.004      # each customer request keeps its connection about 4 ms for application work (pg_sleep), as a request that
                    # runs several statements in one transaction does. This is what makes the pool, not the CPU, the scarce resource.


def make_request_factory(lo, hi, n_cust):
    def make(rng):
        r = rng.random()
        if r < 0.80:
            return ("read", "SELECT o.*, (SELECT pg_sleep(%s)) AS held FROM case8.orders o WHERE order_id = %s", (HOLD_S, rng.randint(lo, hi)))
        if r < 0.95:
            return ("list", "SELECT order_id, order_date, status, (SELECT pg_sleep(%s)) AS held FROM case8.orders WHERE customer_id = %s "
                            "ORDER BY order_date DESC LIMIT 20", (HOLD_S, rng.randint(1, n_cust)))
        return ("write", "UPDATE case8.orders SET status = status WHERE order_id = %s AND (SELECT pg_sleep(%s)) IS NOT NULL",
                (rng.randint(lo, hi), HOLD_S))
    return make


def profile(t, total, peak):
    """Customer request rate at second t: quiet, then a ramp, then the weekly peak."""
    quiet_end, peak_start = 0.22 * total, 0.55 * total
    if t < quiet_end:
        return 0.35 * peak
    if t < peak_start:
        return peak * (0.35 + 0.65 * (t - quiet_end) / (peak_start - quiet_end))
    return peak


class Migration:
    def __init__(self, mode, pool, rec, lo, hi, work, slo_ms, args):
        self.mode, self.pool, self.rec, self.work, self.slo = mode, pool, rec, work, slo_ms
        self.next, self.hi = lo, hi + 1
        self.lock = threading.Lock()
        self.rows_done = 0
        self.stop = threading.Event()
        self.aborted = False
        self.finished_at = None
        self.paused_s = 0.0
        self.pause_events = 0
        self.batch_log = []
        self.total_rows = None
        self.threads = []
        self.live = 0
        self.args = args
        self.allowed = 1
        self.allowed_log = []
        self.max_workers = args.max_workers

    def _claim(self, size):
        with self.lock:
            lo = self.next
            if lo >= self.hi:
                return None
            self.next = lo + size
            return lo, lo + size

    def _run_batch(self, conn, lo, hi):
        cur = conn.execute(BACKFILL, (self.work, lo, hi))
        with self.lock:
            self.rows_done += cur.rowcount

    def _worker(self, index, batch, pause, adaptive):
        try:
            while not self.stop.is_set() and not self.aborted:
                if self.next >= self.hi:
                    return                                       # nothing left to do
                if adaptive and index >= self.allowed:
                    time.sleep(0.2)                              # this worker is switched off by the controller
                    continue
                claim = self._claim(batch)
                if claim is None:
                    return
                try:
                    conn = self.pool.get(timeout=5.0)
                except queue.Empty:
                    with self.lock:
                        self.next = min(self.next, claim[0])     # give the range back
                    continue
                t = time.perf_counter()
                try:
                    self._run_batch(conn, *claim)
                finally:
                    self.pool.put(conn)
                self.batch_log.append((time.monotonic() - self.rec.t0, batch, (time.perf_counter() - t) * 1000.0))
                if pause:
                    time.sleep(pause)
        finally:
            with self.lock:
                self.live -= 1
                if self.live == 0 and self.finished_at is None and not self.aborted and not self.stop.is_set():
                    self.finished_at = time.monotonic() - self.rec.t0

    def _controller(self):
        """Additive increase, multiplicative decrease on the number of migration workers, driven by customer latency."""
        bad_for, healthy_for = 0, 0
        while not self.stop.is_set() and self.live > 0:
            time.sleep(1.0)
            p95 = self.rec.recent_p95(2.0, FG)
            pool_hot = self.pool.in_use >= 0.9 * self.pool.size
            if (p95 == p95 and p95 > self.slo) or pool_hot:
                self.allowed = max(1, self.allowed // 2)
                self.pause_events += 1
                bad_for += 1
                healthy_for = 0
                if bad_for >= 20:
                    self.aborted = True                           # the circuit breaker opens: stop and ask a human
                    return
            else:
                bad_for = 0
                healthy_for += 1
                if healthy_for >= 2 and p95 == p95 and p95 < 0.7 * self.slo:
                    self.allowed = min(self.max_workers, self.allowed + 1)
                    healthy_for = 0
            self.allowed_log.append((round(time.monotonic() - self.rec.t0), self.allowed))

    def start(self):
        spec = {"unthrottled": dict(n=4, batch=25000, pause=0.0, adaptive=False),
                "fixed": dict(n=1, batch=8000, pause=0.4, adaptive=False),
                "adaptive": dict(n=self.args.max_workers, batch=8000, pause=0.05, adaptive=True)}[self.mode]
        self.live = spec["n"]
        self.allowed = 1 if spec["adaptive"] else spec["n"]
        for i in range(spec["n"]):
            t = threading.Thread(target=self._worker, args=(i, spec["batch"], spec["pause"], spec["adaptive"]), daemon=True)
            t.start()
            self.threads.append(t)
        if spec["adaptive"]:
            c = threading.Thread(target=self._controller, daemon=True)
            c.start()
            self.threads.append(c)

    def end(self):
        self.stop.set()
        for t in self.threads:
            t.join(timeout=30)


def sample_loop(rec, pool, loop, mig, stop, out):
    mon = session(connect())
    while not stop.is_set():
        time.sleep(1.0)
        try:
            waiting = mon.execute("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()").fetchone()[0]
            active = mon.execute("SELECT count(*) FROM pg_stat_activity WHERE state = 'active' AND pid <> pg_backend_pid() AND datname = current_database()").fetchone()[0]
        except Exception:
            waiting = active = -1
        out.append({"t": round(time.monotonic() - rec.t0), "pool_in_use": pool.in_use, "queued": loop.q.qsize(),
                    "lock_waiters": waiting, "active_backends": active, "migrated_rows": mig.rows_done})
    mon.close()


def closed_loop_capacity(pool_size, lo, hi, n_cust, seconds=4.0):
    """How many customer requests per second the shared pool can serve when every worker is always busy."""
    import random
    pool = Pool(pool_size)
    make = make_request_factory(lo, hi, n_cust)
    counts = [0] * pool_size
    stop = threading.Event()

    def work(i):
        rng = random.Random(100 + i)
        conn = pool.get(timeout=5)
        while not stop.is_set():
            _, sql, params = make(rng)
            run_sql(conn, sql, params)
            counts[i] += 1
        pool.put(conn)

    ts = [threading.Thread(target=work, args=(i,)) for i in range(pool_size)]
    t0 = time.monotonic()
    for t in ts:
        t.start()
    time.sleep(seconds)
    stop.set()
    for t in ts:
        t.join()
    pool.close()
    return sum(counts) / (time.monotonic() - t0)


def calibrate(admin, pool_size, lo, hi, n_cust):
    capacity = closed_loop_capacity(pool_size, lo, hi, n_cust)
    peak = max(60.0, min(0.6 * capacity, 1500.0))
    # baseline latency at the chosen peak rate, with no migration
    pool = Pool(pool_size)
    rec = Recorder()
    loop = OpenLoop(pool, rec, make_request_factory(lo, hi, n_cust), run_sql, workers=16, timeout_s=1.0, seed=4)
    loop.rate = peak
    rec.reset_clock()
    loop.start()
    time.sleep(6)
    base = summarise(rec.window(1, 6))
    loop.finish()
    pool.close()
    slo = max(15.0, 4.0 * (base["p95_ms"] or 1.0))
    return {"capacity_per_s": round(capacity), "peak_rate_per_s": round(peak), "baseline_p95_ms": base["p95_ms"],
            "slo_p95_ms": round(slo, 1)}


def run_mode(mode, a, cal, n_cust, admin):
    lo, hi = fresh_table(admin)
    total_rows = admin.execute("SELECT count(*) FROM case8.orders").fetchone()[0]
    pool = Pool(a.pool)
    rec = Recorder()
    loop = OpenLoop(pool, rec, make_request_factory(lo, hi, n_cust), run_sql, workers=16, timeout_s=1.0, seed=11)
    loop.rate = profile(0, a.duration, cal["peak_rate_per_s"])
    mig = Migration(mode, pool, rec, lo, hi, a.work, cal["slo_p95_ms"], a)
    mig.total_rows = total_rows
    samples, stop = [], threading.Event()
    rec.reset_clock()
    loop.start()
    mig.start()
    sampler = threading.Thread(target=sample_loop, args=(rec, pool, loop, mig, stop, samples), daemon=True)
    sampler.start()
    t0 = time.monotonic()
    while time.monotonic() - t0 < a.duration:
        loop.rate = profile(time.monotonic() - t0, a.duration, cal["peak_rate_per_s"])
        time.sleep(0.25)
    mig.end()
    loop.finish()
    stop.set()
    sampler.join(timeout=5)
    pool.close()
    quiet = (1.0, 0.22 * a.duration)
    peak = (0.55 * a.duration + 2.0, a.duration)
    res = {"mode": mode, "total_rows": total_rows,
           "migrated_pct": round(100.0 * mig.rows_done / total_rows, 1),
           "finished_at_s": None if mig.finished_at is None else round(mig.finished_at, 1),
           "aborted_by_circuit_breaker": mig.aborted, "pause_events": mig.pause_events,
           "quiet_period": summarise(rec.window(*quiet, FG)), "peak_period": summarise(rec.window(*peak, FG)),
           "pool_in_use_peak_avg": round(sum(s["pool_in_use"] for s in samples if s["t"] >= peak[0]) / max(1, len([s for s in samples if s["t"] >= peak[0]])), 1),
           "lock_waiters_max": max([s["lock_waiters"] for s in samples] or [0])}
    return res, rec, samples


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modes", nargs="+", default=["unthrottled", "fixed", "adaptive"],
                    choices=["unthrottled", "fixed", "adaptive"])
    ap.add_argument("--pool", type=int, default=8, help="connections shared by the customer workload and the migration")
    ap.add_argument("--duration", type=int, default=45, help="seconds per mode")
    ap.add_argument("--work", type=int, default=600, help="per-row cost of the back-fill (higher = longer migration)")
    ap.add_argument("--slo-ms", type=float, default=None,
                    help="adaptive mode: customer p95 (ms) above which the migration backs off (default: 4 x the measured baseline)")
    ap.add_argument("--max-workers", type=int, default=4, help="adaptive mode: most migration workers allowed (1 to 6)")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    a.max_workers = max(1, min(6, a.max_workers))
    admin = session(connect())
    require_soko(admin)
    n_cust = admin.execute("SELECT max(customer_id) FROM soko.customers").fetchone()[0]
    lo, hi = fresh_table(admin)
    print("Calibrating the customer workload (about 15 seconds) ...")
    cal = calibrate(admin, a.pool, lo, hi, n_cust)
    if a.slo_ms:
        cal["slo_p95_ms"] = a.slo_ms
    print("  capacity of the shared pool, no migration : %d requests/s" % cal["capacity_per_s"])
    print("  peak rate used in the drill (60%% of it)   : %d requests/s" % cal["peak_rate_per_s"])
    print("  p95 latency at that peak, no migration    : %s ms" % cal["baseline_p95_ms"])
    print("  service level for the circuit breaker     : p95 above %s ms" % cal["slo_p95_ms"])
    results, all_rows = [], {}
    for mode in a.modes:
        print("\nMode %-12s running %d s ..." % (mode, a.duration))
        res, rec, samples = run_mode(mode, a, cal, n_cust, admin)
        results.append(res)
        all_rows[mode] = (rec, samples)
    print("\nResult (customer requests only; a request that waits more than 1 s counts as failed)")
    print("%-12s | %-9s | %-26s | %-26s | %-8s | %s" % ("mode", "migrated", "QUIET period p95 / failed", "PEAK period p95 / failed",
                                                      "pool use", "notes"))
    for r in results:
        notes = []
        if r["finished_at_s"] is not None:
            notes.append("finished at %ss" % r["finished_at_s"])
        if r["aborted_by_circuit_breaker"]:
            notes.append("ABORTED by the circuit breaker")
        if r["pause_events"]:
            notes.append("%d back-offs" % r["pause_events"])
        print("%-12s | %7.1f %% | %8s ms / %5s %%      | %8s ms / %5s %%      | %4s/%-3d | %s" % (
            r["mode"], r["migrated_pct"], r["quiet_period"]["p95_ms"], r["quiet_period"]["failed_pct"],
            r["peak_period"]["p95_ms"], r["peak_period"]["failed_pct"], r["pool_in_use_peak_avg"], a.pool, "; ".join(notes)))
    print("(The PEAK period is the last 45 %% of the run, starting 2 s after the peak rate is reached. A migration that finishes "
          "inside it, like the unthrottled one, is counted only until it ends; read the timeline for the ramp.)")
    summary = {"parameters": vars(a), "calibration": cal, "modes": results}
    path = write_json("case8_summary.json", summary)
    lines = []
    for mode, (rec, samples) in all_rows.items():
        tl = timeline(rec.rows, {"customers": FG}, a.duration)
        for row, s in zip(tl, samples + [{}] * a.duration):
            row.update({"mode": mode, "pool_in_use": s.get("pool_in_use", ""), "lock_waiters": s.get("lock_waiters", ""),
                        "migrated_rows": s.get("migrated_rows", "")})
            lines.append(row)
    write_csv("case8_timeline.csv", lines)
    print("\nFiles: %s\n       cases/results/case8_timeline.csv" % os.path.relpath(path))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(len(all_rows), 1, figsize=(8, 2.6 * len(all_rows)), sharex=True)
        axes = axes if len(all_rows) > 1 else [axes]
        for ax, (mode, (rec, samples)) in zip(axes, all_rows.items()):
            tl = timeline(rec.rows, {"customers": FG}, a.duration)
            ax.plot([r["t"] for r in tl], [r["customers_p95_ms"] if r["customers_p95_ms"] != "" else None for r in tl], label="customer p95 (ms)")
            ax.axhline(cal["slo_p95_ms"], color="red", linestyle=":", label="service level")
            ax2 = ax.twinx()
            total = max(1, next(r for r in results if r["mode"] == mode)["total_rows"])
            ax2.plot([s["t"] for s in samples], [100.0 * s["migrated_rows"] / total for s in samples],
                     color="green", linestyle="--", label="migration progress (%)")
            ax2.set_ylim(0, 105)
            ax2.set_ylabel("migrated (%)")
            ax.set_ylabel(mode); ax.set_ylim(bottom=0)
            if mode == list(all_rows)[0]:
                ax.legend(loc="upper left", fontsize=8)
        axes[-1].set_xlabel("seconds")
        fig.tight_layout()
        fig.savefig(os.path.join(RESULTS, "case8_timeline.png"), dpi=130)
        print("       cases/results/case8_timeline.png")
    except ImportError:
        print("(Install matplotlib to also get a chart: pip install matplotlib)")
    if not a.keep:
        admin.execute("DROP SCHEMA case8 CASCADE")
        print("Schema case8 removed.")


if __name__ == "__main__":
    main()
