#!/usr/bin/env python3
"""
case7_index_drop.py - Case 7 drill: one dropped index, an exhausted worker pool, and unrelated requests that fail.

    python cases/case7_index_drop.py                 run the whole drill (about 2 minutes)
    python cases/case7_index_drop.py --workers 8 --timeout 1.0 --slow-share 0.3 --keep

Read the honest limits first. The Stripe report of 2015-10-08 does not name its database product, and the drill runs on
PostgreSQL, so it is an ANALOGY of the mechanism, not a replica of Stripe's system. The mechanism is the same:
(1) a request type depends on an index; (2) the index is dropped without proof that a replacement exists;
(3) the requests of that type become slow and hold the application's workers; (4) requests that never used the index queue
behind them, time out and fail; (5) rebuilding takes minutes, so a degraded mode is the only fast mitigation.

The drill works in its own schema (case7). It never touches your Lab A tables, and it removes the schema at the end.

Phases:  A baseline  ->  B the old index is dropped  ->  C degraded mode while the index is rebuilt  ->  D recovered
"""
import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (OpenLoop, Pool, Recorder, RESULTS, connect, percentile, require_soko, run_sql, session,   # noqa: E402
                     summarise, timeline, write_csv, write_json)

OLD = "case7_orders_customer_old_idx"
NEW = "case7_orders_customer_new_idx"
SLOW_SQL = ("SELECT order_id, order_date, status, total_amount FROM case7.orders "
            "WHERE customer_id = %s ORDER BY order_date DESC LIMIT 20")
FAST_SQL = [("customer_profile", "SELECT * FROM soko.customers WHERE customer_id = %s"),
            ("product_page", "SELECT * FROM soko.products WHERE product_id = %s")]


def setup(conn):
    print("Setup: copying soko.orders into schema case7 (about 15 seconds) ...")
    conn.execute("DROP SCHEMA IF EXISTS case7 CASCADE")
    conn.execute("CREATE SCHEMA case7")
    conn.execute("CREATE TABLE case7.orders AS SELECT * FROM soko.orders")
    conn.execute("ALTER TABLE case7.orders ADD PRIMARY KEY (order_id)")
    conn.execute("CREATE INDEX %s ON case7.orders (customer_id) INCLUDE (order_date, status)" % OLD)
    conn.execute("VACUUM ANALYZE case7.orders")
    n_cust = conn.execute("SELECT max(customer_id) FROM soko.customers").fetchone()[0]
    n_prod = conn.execute("SELECT max(product_id) FROM soko.products").fetchone()[0]
    return n_cust, n_prod


def median_ms(conn, sql, params_fn, repeats):
    xs = []
    for i in range(repeats):
        t = time.perf_counter()
        run_sql(conn, sql, params_fn(i))
        xs.append((time.perf_counter() - t) * 1000.0)
    return percentile(xs, 50)


def calibrate(conn, n_cust, n_prod, workers, share):
    cust = lambda i: (1 + (i * 7919) % n_cust,)
    prod = lambda i: (1 + (i * 104729) % n_prod,)
    fast = (median_ms(conn, FAST_SQL[0][1], cust, 40) + median_ms(conn, FAST_SQL[1][1], prod, 40)) / 2
    with_idx = median_ms(conn, SLOW_SQL, cust, 40)
    conn.execute("SET enable_indexscan = off; SET enable_bitmapscan = off; SET enable_indexonlyscan = off")
    without = median_ms(conn, SLOW_SQL, cust, 6)
    conn.execute("RESET enable_indexscan; RESET enable_bitmapscan; RESET enable_indexonlyscan")
    mean_s = share * without / 1000.0 + (1 - share) * fast / 1000.0
    rate = max(20.0, min(600.0, 1.3 * workers / mean_s))
    return {"fast_ms": round(fast, 2), "slow_with_index_ms": round(with_idx, 2), "slow_without_index_ms": round(without, 1),
            "arrival_rate_per_s": round(rate, 1)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=8, help="size of the application worker pool (also the connection pool)")
    ap.add_argument("--timeout", type=float, default=1.0, help="seconds a client waits before it gives up")
    ap.add_argument("--slow-share", type=float, default=0.3, help="share of requests that need the dropped index")
    ap.add_argument("--min-degraded", type=float, default=10.0,
                    help="minimum seconds of degraded mode (a real rebuild takes much longer than on this small table)")
    ap.add_argument("--keep", action="store_true", help="keep the schema case7 afterwards (for your own experiments)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    admin = session(connect())
    require_soko(admin)
    n_cust, n_prod = setup(admin)
    cal = calibrate(admin, n_cust, n_prod, a.workers, a.slow_share)
    print("Calibration on your computer:")
    print("  unrelated request (primary-key lookup)      %7.2f ms" % cal["fast_ms"])
    print("  index-dependent request WITH the index      %7.2f ms" % cal["slow_with_index_ms"])
    print("  index-dependent request WITHOUT the index   %7.1f ms   (sequential scan)" % cal["slow_without_index_ms"])
    print("  arrival rate chosen for the drill           %7.1f requests per second" % cal["arrival_rate_per_s"])
    print("  (the rate is 1.3 times what the worker pool could serve if the index were missing)\n")

    rec = Recorder()
    pool = Pool(a.workers)
    state = {"degraded": False}

    def make_request(rng):
        if rng.random() < a.slow_share:
            if state["degraded"]:
                return ("slow_degraded", None, None)
            return ("slow", SLOW_SQL, (rng.randint(1, n_cust),))
        name, sql = FAST_SQL[rng.randint(0, 1)]
        return (name, sql, (rng.randint(1, n_cust if name == "customer_profile" else n_prod),))

    def run_request(conn, sql, params):
        if sql is None:                                  # degraded mode: the application skips the database
            return
        run_sql(conn, sql, params)

    loop = OpenLoop(pool, rec, make_request, run_request, workers=a.workers, timeout_s=a.timeout, seed=a.seed)
    loop.rate = cal["arrival_rate_per_s"]
    for c in pool.conns:
        c.execute("SET statement_timeout = %d" % int(a.timeout * 5000))
    marks = {}
    rebuild = {"seconds": None}

    def rebuild_index():
        c = session(connect())
        c.execute("SET maintenance_work_mem = '256MB'")
        t = time.perf_counter()
        c.execute("CREATE INDEX %s ON case7.orders (customer_id) INCLUDE (order_date, status)" % NEW)
        rebuild["seconds"] = time.perf_counter() - t
        c.close()

    rec.reset_clock()
    loop.start()
    print("Phase A: baseline, the index exists (10 s)")
    time.sleep(10)
    marks["A_end"] = time.monotonic() - rec.t0
    time.sleep(1.2)
    ev = admin.execute("SELECT indexrelname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid)) "
                       "FROM pg_stat_user_indexes WHERE schemaname = 'case7' AND relname = 'orders' ORDER BY 1").fetchall()
    print("  Evidence that the operator could have read BEFORE the drop (pg_stat_user_indexes):")
    for name, scans, size in ev:
        print("    %-34s scans since start: %-8s size: %s" % (name, scans, size))
    admin.execute("DROP INDEX case7.%s" % OLD)
    marks["drop_at"] = time.monotonic() - rec.t0
    print("Phase B: the old index was dropped with no replacement (20 s)")
    time.sleep(20)
    marks["B_end"] = time.monotonic() - rec.t0
    print("Phase C: degraded mode on, index being rebuilt ...")
    state["degraded"] = True
    th = threading.Thread(target=rebuild_index)
    th.start()
    th.join()
    left = a.min_degraded - (time.monotonic() - rec.t0 - marks["B_end"])
    time.sleep(max(left, 0.0) + 2)
    marks["C_end"] = time.monotonic() - rec.t0
    state["degraded"] = False
    print("  rebuild finished in %.1f s on %s rows (the rebuild time grows with the table; Stripe estimated more than an hour)"
          % (rebuild["seconds"], format(admin.execute("SELECT count(*) FROM case7.orders").fetchone()[0], ",")))
    print("Phase D: normal service again, index restored (10 s)")
    time.sleep(10)
    marks["D_end"] = time.monotonic() - rec.t0
    loop.finish()
    pool.close()

    groups = {"unrelated": {"customer_profile", "product_page"}, "dependent": {"slow", "slow_degraded"}}
    spans = {"A baseline": (0, marks["A_end"]), "B index dropped": (marks["drop_at"] + 1, marks["B_end"]),
             "C degraded mode": (marks["B_end"], marks["C_end"]), "D recovered": (marks["C_end"] + 1, marks["D_end"])}
    summary = {"parameters": vars(a), "calibration": cal, "rebuild_seconds": round(rebuild["seconds"], 1), "phases": {},
               "old_index_scans_before_drop": next((int(sc) for nm, sc, _ in ev if nm == OLD), None)}
    print("\nResult (client timeout %.1f s; a request that waits longer counts as failed)" % a.timeout)
    print("%-17s | %-34s | %-34s" % ("phase", "UNRELATED requests (never used the index)", "INDEX-DEPENDENT requests"))
    print("%-17s | %-10s %-10s %-12s | %-10s %-10s %-12s" % ("", "failed %", "p50 ms", "p95 ms", "failed %", "p50 ms", "p95 ms"))
    for name, (lo, hi) in spans.items():
        u = summarise(rec.window(lo, hi, groups["unrelated"]))
        d = summarise(rec.window(lo, hi, groups["dependent"]))
        deg = len([r for r in rec.window(lo, hi, {"slow_degraded"})])
        summary["phases"][name] = {"unrelated": u, "dependent": d, "degraded_responses": deg}
        fmt = lambda v: "-" if v is None else v
        print("%-17s | %-10s %-10s %-12s | %-10s %-10s %-12s" % (name, u["failed_pct"], fmt(u["p50_ms"]), fmt(u["p95_ms"]),
                                                               d["failed_pct"], fmt(d["p50_ms"]), fmt(d["p95_ms"])))
    print("Degraded responses served in phase C (answered without data): %d" % summary["phases"]["C degraded mode"]["degraded_responses"])
    seconds = int(marks["D_end"]) + 1
    path_csv = write_csv("case7_timeline.csv", timeline(rec.rows, groups, seconds))
    path_json = write_json("case7_summary.json", summary)
    print("\nFiles: %s\n       %s" % (os.path.relpath(path_csv), os.path.relpath(path_json)))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        tl = timeline(rec.rows, groups, seconds)
        fig, ax = plt.subplots(figsize=(8, 3.6))
        ax.plot([r["t"] for r in tl], [r["unrelated_failed"] / max(r["unrelated_ok"] + r["unrelated_failed"], 1) * 100 for r in tl],
                label="unrelated requests failed (%)")
        ax.plot([r["t"] for r in tl], [r["dependent_failed"] / max(r["dependent_ok"] + r["dependent_failed"], 1) * 100 for r in tl],
                label="index-dependent requests failed (%)")
        for key, text in (("drop_at", "index dropped"), ("B_end", "degraded mode + rebuild"), ("C_end", "index back")):
            ax.axvline(marks[key], color="grey", linestyle=":")
            ax.text(marks[key] + 0.3, 92, text, fontsize=8, rotation=90, va="top")
        ax.set_xlabel("seconds"); ax.set_ylabel("failed requests (%)"); ax.set_ylim(0, 100); ax.legend(loc="upper right")
        fig.tight_layout()
        fig.savefig(os.path.join(RESULTS, "case7_timeline.png"), dpi=130)
        print("       cases/results/case7_timeline.png")
    except ImportError:
        print("(Install matplotlib to also get a chart: pip install matplotlib)")
    if not a.keep:
        admin.execute("DROP SCHEMA case7 CASCADE")
        print("Schema case7 removed.")


if __name__ == "__main__":
    main()
