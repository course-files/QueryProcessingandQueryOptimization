#!/usr/bin/env python3
"""
collect_evidence.py - Lab A

Reads the state of YOUR Soko database and writes submission/evidence.json.
The file records what is true of your database now (row counts, the indexes and statistics
objects you created, and how the optimizer plans a few probe queries). It does not record
anything you can only know by thinking: those answers go in submission/lab_a_submission.md.

    python tools/collect_evidence.py            (run it when you reach the end of Lab A)

Connection settings default to the ones in docker-compose.yml. Override with the standard
environment variables PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE.
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import connect, explain_json, walk          # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "submission", "evidence.json")

PROBES = [
    ("email_lookup",
     "SELECT * FROM soko.customers WHERE lower(email) = 'user4242@soko.example.co.ke'"),
    ("october_revenue",
     "SELECT sum(total_amount) FROM soko.orders WHERE order_date >= DATE '2026-10-01' AND order_date < DATE '2026-11-01'"),
    ("westlands_in_nairobi",
     "SELECT * FROM soko.orders WHERE delivery_county = 'Nairobi' AND delivery_town = 'Westlands'"),
    ("westlands_in_mombasa",
     "SELECT * FROM soko.orders WHERE delivery_county = 'Mombasa' AND delivery_town = 'Westlands'"),
    ("group_by_geography",
     "SELECT delivery_county, delivery_town, count(*) FROM soko.orders GROUP BY 1, 2"),
    ("flash_sale_count",
     "SELECT count(*) FROM soko.orders WHERE status = 'flash_sale'"),
]


def q_error(est, act):
    est, act = max(float(est), 1.0), max(float(act), 1.0)
    return max(est / act, act / est)


def describe_probe(cur, name, sql):
    cur.execute("SET max_parallel_workers_per_gather = 0")
    root = explain_json(cur, sql, analyze=True)
    plan = root["Plan"]
    nodes = list(walk(plan))
    # the node that the question is about: the one that reads the table or does the grouping
    focus = next((n for n in nodes if n["Node Type"] in ("Index Scan", "Index Only Scan", "Bitmap Heap Scan",
                                                         "Seq Scan", "HashAggregate", "GroupAggregate")), plan)
    if name == "group_by_geography":
        focus = next((n for n in nodes if n["Node Type"] in ("HashAggregate", "GroupAggregate")), plan)
    loops = max(focus.get("Actual Loops", 1), 1)
    return {
        "probe": name,
        "root_node": plan["Node Type"],
        "focus_node": focus["Node Type"],
        "index_name": focus.get("Index Name"),
        "estimated_rows": focus.get("Plan Rows"),
        "actual_rows": focus.get("Actual Rows", 0) * loops,
        "q_error": round(q_error(focus.get("Plan Rows", 1), focus.get("Actual Rows", 0) * loops), 3),
        "node_types": [n["Node Type"] for n in nodes],
    }


def main():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT student_number, seed, server_version FROM soko.lab_meta")
        meta = cur.fetchone()
        if not meta:
            sys.exit("The table soko.lab_meta is empty. Run lab-a-core/sql/02_generate_data.sql first.")
        cur.execute("SELECT version()")
        version = cur.fetchone()[0]

        counts = {}
        for t in ("customers", "products", "orders", "order_items"):
            cur.execute(f"SELECT count(*) FROM soko.{t}")
            counts[t] = cur.fetchone()[0]
        cur.execute("SELECT status, count(*) FROM soko.orders GROUP BY 1")
        by_status = {k: v for k, v in cur.fetchall()}
        cur.execute("SELECT delivery_county, count(*) FROM soko.orders WHERE status <> 'flash_sale' GROUP BY 1")
        by_county = {k: v for k, v in cur.fetchall()}
        cur.execute("SELECT customer_id, count(*) FROM soko.orders WHERE status <> 'flash_sale' GROUP BY 1 ORDER BY 2 DESC LIMIT 1")
        hot = cur.fetchone()

        cur.execute("""SELECT tablename, indexname, indexdef FROM pg_indexes
                       WHERE schemaname = 'soko' AND indexname NOT LIKE '%_pkey' ORDER BY 1, 2""")
        indexes = [{"table": a, "name": b, "definition": c} for a, b, c in cur.fetchall()]
        cur.execute("""SELECT stxname, stxkind::text, (SELECT array_agg(attname ORDER BY attnum)
                                                      FROM pg_attribute a WHERE a.attrelid = stxrelid AND a.attnum = ANY (stxkeys))
                       FROM pg_statistic_ext WHERE stxnamespace = 'soko'::regnamespace ORDER BY 1""")
        stats = [{"name": a, "kinds": b, "columns": c} for a, b, c in cur.fetchall()]
        cur.execute("SELECT coalesce(reloptions::text, '') FROM pg_class WHERE oid = 'soko.orders'::regclass")
        reloptions = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM soko.orders WHERE status = 'flash_sale'")
        flash_rows = cur.fetchone()[0]
        cur.execute("SELECT pg_relation_size('soko.orders'), reltuples::bigint, relpages FROM pg_class WHERE oid='soko.orders'::regclass")
        size, reltuples, relpages = cur.fetchone()

        probes = [describe_probe(cur, n, s) for n, s in PROBES if not (n == "flash_sale_count" and flash_rows == 0)]

    doc = {
        "schema_version": 1,
        "collected_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "student_number": meta[0],
        "seed": meta[1],
        "generated_on_server_version": meta[2],
        "server_version": version,
        "counts": counts,
        "orders_by_status": by_status,
        "orders_by_county": by_county,
        "busiest_customer": {"customer_id": hot[0], "orders": hot[1]},
        "flash_sale_rows": flash_rows,
        "orders_table": {"bytes": size, "reltuples": reltuples, "relpages": relpages},
        "orders_reloptions": reloptions,
        "indexes": indexes,
        "extended_statistics": stats,
        "probes": probes,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, default=str)
    print(f"Wrote {os.path.normpath(OUT)}")
    print(f"  student {meta[0]}, seed {meta[1]}, {len(indexes)} indexes, {len(stats)} statistics objects, {len(probes)} probes")
    print("Next: commit submission/evidence.json together with submission/lab_a_submission.md")


if __name__ == "__main__":
    main()
