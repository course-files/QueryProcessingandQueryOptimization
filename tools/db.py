"""Shared connection helper for the lab tools.

The settings come from the .env file in the repository root (see tools/make_env.py) or from the
standard PG* environment variables. There is no default password.
"""
import os
import sys

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from envload import pg_settings          # noqa: E402


def connect(dbname=None, autocommit=True):
    return psycopg.connect(autocommit=autocommit, **pg_settings(dbname))


def explain_json(cur, sql, analyze=True):
    """Run EXPLAIN and return the root plan dictionary."""
    opts = "ANALYZE, TIMING OFF, FORMAT JSON" if analyze else "FORMAT JSON"
    cur.execute(f"EXPLAIN ({opts}) {sql}")
    doc = cur.fetchone()[0]
    if isinstance(doc, str):
        import json
        doc = json.loads(doc)
    return doc[0]


def walk(plan):
    """Yield every node of a plan tree, parents before children."""
    yield plan
    for child in plan.get("Plans", []):
        yield from walk(child)
