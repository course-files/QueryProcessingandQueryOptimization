#!/usr/bin/env python3
"""
q_error.py - Lab B (MSc extension)

Runs EXPLAIN (ANALYZE, FORMAT JSON) for one query and prints the q-error of every plan node.

    q-error = max(estimate / actual, actual / estimate)       (both clamped to at least 1)

A q-error of 1 is a perfect estimate; a q-error of 100 means the optimizer was wrong by a factor of 100,
in either direction. Under-estimates (the optimizer expected fewer rows than it got) are usually the
dangerous ones, because they tempt it into nested loops.

Examples
    python tools/q_error.py --job 1a
    python tools/q_error.py --job 32b --csv results/32b.csv
    python tools/q_error.py --file my_query.sql --timeout 600

Rows are compared PER LOOP: the executor reports both "Plan Rows" and "Actual Rows" per execution of the node.
Parallel workers are switched off for the session so that the comparison is not distorted.
This replaces the old YAML-based scripts (kept in git history and in legacy/).
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import connect, walk                         # noqa: E402

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def q_error(est, act):
    est, act = max(float(est), 1.0), max(float(act), 1.0)
    return max(est / act, act / est)


def label(node):
    rel = node.get("Alias") or node.get("Relation Name") or ""
    idx = node.get("Index Name")
    extra = f" using {idx}" if idx else ""
    return f"{node['Node Type']}{(' on ' + rel) if rel else ''}{extra}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--job", help="a Join Order Benchmark query name, for example 1a or 32b")
    g.add_argument("--file", help="path to a .sql file holding one query")
    ap.add_argument("--dbname", default=os.environ.get("PGDATABASE", "imdb"))
    ap.add_argument("--timeout", type=int, default=300, help="statement timeout in seconds (default 300)")
    ap.add_argument("--csv", help="also write the per-node table to this CSV file")
    a = ap.parse_args()

    path = a.file or os.path.join(REPO, "Join-Order-Benchmark-queries", f"{a.job}.sql")
    with open(path, encoding="utf-8") as f:
        sql = f.read().strip().rstrip(";")

    with connect(dbname=a.dbname) as conn, conn.cursor() as cur:
        cur.execute("SET search_path TO imdb_schema, public")
        cur.execute("SET max_parallel_workers_per_gather = 0")
        cur.execute(f"SET statement_timeout = '{a.timeout}s'")
        cur.execute("EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) " + sql)
        doc = cur.fetchone()[0]
        doc = json.loads(doc) if isinstance(doc, str) else doc

    root = doc[0]
    rows, depth = [], {}

    def visit(node, d):
        loops = node.get("Actual Loops", 1)
        if loops:
            est, act = node.get("Plan Rows", 1), node.get("Actual Rows", 0)
            rows.append({"depth": d, "node": label(node), "estimated_rows": est, "actual_rows": act,
                         "loops": loops, "q_error": round(q_error(est, act), 2),
                         "direction": "under" if est < act else ("over" if est > act else "exact")})
        for c in node.get("Plans", []):
            visit(c, d + 1)

    visit(root["Plan"], 0)
    print(f"\nQuery: {os.path.basename(path)}    execution time: {root.get('Execution Time', float('nan')):.0f} ms    planning: {root.get('Planning Time', float('nan')):.1f} ms\n")
    print(f"{'node':<78}{'estimated':>12}{'actual':>12}{'loops':>8}{'q-error':>10}  dir")
    for r in rows:
        name = ("  " * r["depth"] + r["node"])[:77]
        print(f"{name:<78}{r['estimated_rows']:>12,}{r['actual_rows']:>12,}{r['loops']:>8,}{r['q_error']:>10,.1f}  {r['direction']}")
    worst = max(rows, key=lambda r: r["q_error"])
    joins = [r for r in rows if "Join" in r["node"] or "Nested Loop" in r["node"]]
    print(f"\nWorst node : {worst['node']}  (q-error {worst['q_error']:,.1f}, {worst['direction']}-estimate)")
    print(f"Joins      : {len(joins)}   largest join q-error: {max([r['q_error'] for r in joins], default=1):,.1f}")
    if a.csv:
        os.makedirs(os.path.dirname(os.path.abspath(a.csv)), exist_ok=True)
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"Wrote {a.csv}")


if __name__ == "__main__":
    main()
