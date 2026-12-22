#!/usr/bin/env python3
"""
learned_ce.py - Lab B, Part 6 (optional): a small learned cardinality estimator, compared with PostgreSQL.

    python tools/learned_ce.py cube                      build the exact-count cube (about 1 to 5 minutes, once)
    python tools/learned_ce.py run --student 123456      generate the workloads, train, evaluate, write the files
    python tools/learned_ce.py verify --student 123456   marker's tool: recompute the true sizes and PostgreSQL's estimates

What it is. A QUERY-DRIVEN estimator in the spirit of Kipf et al. (2019): each query is turned into a feature vector, a neural
network is trained on queries whose true result size is known, and the network then predicts the result size of new queries.
What it is not. It is NOT MSCN. MSCN encodes the tables, the joins and the predicates as three separate sets, adds bitmaps of
qualifying sample tuples, and is trained to minimise the q-error. This model flattens a fixed query template (one or two tables,
a kind filter, a year range, a role filter) into one vector and minimises the squared error of the logarithm of the size.
It is deliberately small so that it trains in seconds on a laptop. Read the conclusions of Part 6 with that in mind.

Two models are trained:
    A  query features only                         (a pure query-driven model)
    B  query features + log of PostgreSQL's own estimate (a model that learns a CORRECTION to the optimizer)
and compared with PostgreSQL on
    test    queries drawn from the same distribution as the training queries
    shift   queries that contain a kind of title that the training queries never contained (workload drift)
"""
import argparse
import csv
import hashlib
import json
import os
import random
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import connect          # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SUBMISSION = os.path.join(ROOT, "submission")
CUBE_SQL = os.path.join(ROOT, "lab-b-msc-extension", "sql", "b6_cube.sql")
N_TRAIN, N_TEST, N_SHIFT = 5000, 1000, 600

# Three fixed queries that every student gets, so that the cube can be checked against values fixed by the IMDb data.
ANCHORS = [
    ("anchor1", {"kinds": [1], "y1": 1990, "y2": 1999, "roles": None}),
    ("anchor2", {"kinds": [1], "y1": 1990, "y2": 1999, "roles": [1, 2]}),
    ("anchor3", {"kinds": [1, 3], "y1": 2000, "y2": 2005, "roles": [8]}),
]


# --------------------------------------------------------------------------------------------------------------------
# The cube and the exact cardinalities
# --------------------------------------------------------------------------------------------------------------------
class Cube:
    """The two count tables as numpy arrays, indexed [kind_id, year - Y0, role_id]."""

    def __init__(self, conn):
        t = conn.execute("SELECT kind_id, production_year, n FROM imdb_schema.ce_cube_title").fetchall()
        j = conn.execute("SELECT kind_id, production_year, role_id, n FROM imdb_schema.ce_cube_join").fetchall()
        self.kinds = sorted({r[0] for r in t})
        self.y0 = min(r[1] for r in t)
        self.y1 = max(r[1] for r in t)
        self.roles = sorted({r[2] for r in j})
        ny = self.y1 - self.y0 + 1
        self.T = np.zeros((max(self.kinds) + 1, ny), dtype=np.int64)
        self.J = np.zeros((max(self.kinds) + 1, ny, max(self.roles) + 1), dtype=np.int64)
        for k, y, n in t:
            self.T[k, y - self.y0] = n
        for k, y, r, n in j:
            self.J[k, y - self.y0, r] = n
        self.total_title = int(self.T.sum())
        self.total_join = int(self.J.sum())
        self.cells = (len(t), len(j))

    def true_card(self, q):
        a, b = q["y1"] - self.y0, q["y2"] - self.y0 + 1
        if q["roles"] is None:
            return int(self.T[q["kinds"], a:b].sum())
        return int(self.J[np.ix_(q["kinds"], range(a, b), q["roles"])].sum())


def sql_for(q):
    kinds = ", ".join(str(k) for k in q["kinds"])
    base = ("FROM imdb_schema.title t WHERE t.kind_id IN (%s) AND t.production_year BETWEEN %d AND %d"
            % (kinds, q["y1"], q["y2"]))
    if q["roles"] is None:
        return "SELECT 1 " + base
    return ("SELECT 1 FROM imdb_schema.title t JOIN imdb_schema.cast_info ci ON ci.movie_id = t.id "
            "WHERE t.kind_id IN (%s) AND t.production_year BETWEEN %d AND %d AND ci.role_id IN (%s)"
            % (kinds, q["y1"], q["y2"], ", ".join(str(r) for r in q["roles"])))


def count_sql_for(q):
    return sql_for(q).replace("SELECT 1", "SELECT count(*)", 1)


def pg_estimate(conn, q):
    doc = conn.execute("EXPLAIN (FORMAT JSON) " + sql_for(q)).fetchone()[0]
    if isinstance(doc, str):
        doc = json.loads(doc)
    return float(doc[0]["Plan"]["Plan Rows"])


# --------------------------------------------------------------------------------------------------------------------
# Workloads
# --------------------------------------------------------------------------------------------------------------------
def make_queries(rng, n, cube, kinds_allowed, must_include=None, join_share=0.6):
    out = []
    yrs_lo, yrs_hi = 1900, min(cube.y1, 2015)
    while len(out) < n:
        k = rng.randint(1, min(3, len(kinds_allowed)))
        kinds = sorted(rng.sample(kinds_allowed, k))
        if must_include is not None and must_include not in kinds:
            kinds = sorted(set(kinds[:-1] + [must_include]))
        w = rng.choice([rng.randint(0, 5), rng.randint(6, 20), rng.randint(21, 60)])
        y1 = rng.randint(yrs_lo, yrs_hi)
        y2 = min(y1 + w, cube.y1)
        roles = None
        if rng.random() < join_share:
            roles = sorted(rng.sample([r for r in cube.roles if r >= 1], rng.randint(1, 4)))
        q = {"kinds": kinds, "y1": y1, "y2": y2, "roles": roles}
        if cube.true_card(q) > 0:                          # an empty result has no q-error; real systems must still handle it
            out.append(q)
    return out


def featurise(q, cube, pg=None):
    kinds = np.zeros(max(cube.kinds) + 1)
    kinds[q["kinds"]] = 1
    roles = np.zeros(max(cube.roles) + 1)
    if q["roles"]:
        roles[q["roles"]] = 1
    span = cube.y1 - cube.y0
    row = list(kinds[1:]) + [(q["y1"] - cube.y0) / span, (q["y2"] - cube.y0) / span, (q["y2"] - q["y1"]) / span,
                             1.0 if q["roles"] else 0.0] + list(roles[1:])
    if pg is not None:
        row.append(np.log10(max(pg, 1.0)))
    return row


def q_errors(est, true):
    est, true = np.maximum(np.asarray(est, float), 1.0), np.maximum(np.asarray(true, float), 1.0)
    return np.maximum(est / true, true / est)


def stats(qe):
    return {"median": float(np.percentile(qe, 50)), "p90": float(np.percentile(qe, 90)), "p95": float(np.percentile(qe, 95)),
            "p99": float(np.percentile(qe, 99)), "max": float(qe.max())}


def build_workloads(student, cube):
    rng = random.Random(int(student))
    count_by_kind = {k: int(cube.T[k].sum()) for k in cube.kinds}
    holdout = max(count_by_kind, key=count_by_kind.get)           # the kind with the most titles (episode in IMDb)
    train_kinds = [k for k in cube.kinds if k != holdout]
    train = make_queries(rng, N_TRAIN, cube, train_kinds)
    test = make_queries(rng, N_TEST, cube, train_kinds)
    shift = make_queries(rng, N_SHIFT, cube, cube.kinds, must_include=holdout)
    anchors = [q for _, q in ANCHORS]
    return holdout, train, test, shift, anchors


def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


# --------------------------------------------------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------------------------------------------------
def cmd_cube(a):
    conn = connect("imdb")
    conn.execute("SET search_path TO imdb_schema, public")
    t = time.time()
    with open(CUBE_SQL, encoding="utf-8") as handle:
        sql = handle.read()
    for stmt in sql.split(";"):
        body = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
        if body:
            cur = conn.execute(body)
            if cur.description:
                for name, cells, rows in cur.fetchall():
                    name = name.decode() if isinstance(name, bytes) else name
                    print("  %-14s cells %-8s rows %s" % (name, cells, rows))
    print("Cube built in %.0f s." % (time.time() - t))


def cmd_run(a):
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    import sklearn
    conn = connect("imdb")
    conn.execute("SET max_parallel_workers_per_gather = 0")
    try:
        cube = Cube(conn)
    except Exception:
        sys.exit("The cube tables do not exist. Run:  python tools/learned_ce.py cube")
    holdout, train, test, shift, anchors = build_workloads(a.student, cube)
    print("Cube: %d + %d cells; %s title rows, %s join rows" % (cube.cells[0], cube.cells[1],
                                                                  format(cube.total_title, ","), format(cube.total_join, ",")))
    print("Held-out kind (never in training queries): kind_id %d" % holdout)
    t = time.time()
    sets = {"train": train, "test": test, "shift": shift, "anchor": anchors}
    truth = {k: np.array([cube.true_card(q) for q in v], float) for k, v in sets.items()}
    pg = {k: np.array([pg_estimate(conn, q) for q in v], float) for k, v in sets.items()}
    print("Labelled %d queries and collected PostgreSQL's estimates in %.0f s" % (sum(len(v) for v in sets.values()), time.time() - t))

    def design(k, with_pg):
        return np.array([featurise(q, cube, pg[k][i] if with_pg else None) for i, q in enumerate(sets[k])])

    results, preds = {}, {}
    for name, with_pg in (("A_query_only", False), ("B_query_plus_pg_estimate", True)):
        t = time.time()
        scaler = StandardScaler().fit(design("train", with_pg))
        y = np.log10(truth["train"])
        mu, sd = y.mean(), y.std()
        model = MLPRegressor(hidden_layer_sizes=(64, 64), activation="relu", solver="adam", max_iter=400, early_stopping=True,
                             n_iter_no_change=15, random_state=int(a.student) % 2**31)
        model.fit(scaler.transform(design("train", with_pg)), (y - mu) / sd)
        for k in ("test", "shift", "anchor"):
            preds[(name, k)] = 10 ** (model.predict(scaler.transform(design(k, with_pg))) * sd + mu)
        print("Trained model %s in %.1f s (%d iterations)" % (name, time.time() - t, model.n_iter_))
    for k in ("test", "shift"):
        results[k] = {"postgres": stats(q_errors(pg[k], truth[k]))}
        for name in ("A_query_only", "B_query_plus_pg_estimate"):
            results[k][name] = stats(q_errors(preds[(name, k)], truth[k]))
    print("\nq-error (1 is perfect; smaller is better)")
    print("%-8s %-26s %9s %9s %9s %9s %12s" % ("queries", "estimator", "median", "p90", "p95", "p99", "max"))
    for k in ("test", "shift"):
        for est, s in results[k].items():
            print("%-8s %-26s %9.2f %9.2f %9.2f %9.2f %12.1f" % (k, est, s["median"], s["p90"], s["p95"], s["p99"], s["max"]))
    os.makedirs(SUBMISSION, exist_ok=True)
    path_csv = os.path.join(SUBMISSION, "part6_queries.csv")
    with open(path_csv, "w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle)
        w.writerow(["set", "id", "sql", "true_rows", "postgres_estimate", "model_a_estimate", "model_b_estimate"])
        for k in ("test", "shift", "anchor"):
            for i, q in enumerate(sets[k]):
                w.writerow([k, i, count_sql_for(q), int(truth[k][i]), round(pg[k][i], 1),
                            round(preds[("A_query_only", k)][i], 1), round(preds[("B_query_plus_pg_estimate", k)][i], 1)])
    info = {"student": str(a.student), "workload_seed": int(a.student), "held_out_kind": holdout,
            "n_train": len(train), "n_test": len(test), "n_shift": len(shift),
            "workload_fingerprint": sha([train[:50], test[:50], shift[:50]]),
            "cube_cells_title": cube.cells[0], "cube_cells_join": cube.cells[1],
            "cube_total_title": cube.total_title, "cube_total_join": cube.total_join,
            "anchors_true": [int(x) for x in truth["anchor"]],
            "sklearn": sklearn.__version__, "numpy": np.__version__, "results": results}
    with open(os.path.join(SUBMISSION, "part6_results.json"), "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=2)
    print("\nWritten: submission/part6_results.json and submission/part6_queries.csv")
    print("Copy the numbers you need into the evidence block of submission/lab_b_submission.md (Part 6).")


def cmd_verify(a):
    """For the marker: recompute true sizes (with real COUNT(*) on a sample) and PostgreSQL estimates for a submitted CSV."""
    conn = connect("imdb")
    conn.execute("SET max_parallel_workers_per_gather = 0")
    cube = Cube(conn)
    holdout, train, test, shift, anchors = build_workloads(a.student, cube)
    expect = {"test": test, "shift": shift, "anchor": anchors}
    rows = list(csv.DictReader(open(os.path.join(SUBMISSION, "part6_queries.csv"), encoding="utf-8")))
    bad = 0
    for k, qs in expect.items():
        part = [r for r in rows if r["set"] == k]
        if len(part) != len(qs):
            print("FAIL  %s: %d rows in the CSV, %d expected for this student number" % (k, len(part), len(qs)))
            bad += 1
            continue
        mism = sum(1 for r, q in zip(part, qs) if r["sql"] != count_sql_for(q))
        mism_true = sum(1 for r, q in zip(part, qs) if int(r["true_rows"]) != cube.true_card(q))
        est_off = sum(1 for r, q in zip(part, qs)
                      if max(float(r["postgres_estimate"]), 1) / max(pg_estimate(conn, q), 1) not in (1.0,)
                      and not (0.85 <= max(float(r["postgres_estimate"]), 1) / max(pg_estimate(conn, q), 1) <= 1.18))
        print("%-6s queries differ from this student's workload: %d   true sizes differ from the cube: %d   "
              "PostgreSQL estimates more than 15%% off: %d" % (k, mism, mism_true, est_off))
        bad += mism + mism_true
    rng = random.Random(1)
    sample = rng.sample([r for r in rows if r["set"] == "test"], min(a.count, len(rows)))
    print("Running %d real COUNT(*) queries to confirm the cube ..." % len(sample))
    for r in sample:
        got = conn.execute(r["sql"]).fetchone()[0]
        flag = "ok" if got == int(r["true_rows"]) else "MISMATCH"
        bad += flag != "ok"
        print("  %-9s true %-10d csv %-10s" % (flag, got, r["true_rows"]))
    print("RESULT:", "consistent" if bad == 0 else "%d problem(s) found" % bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cube")
    for name in ("run", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--student", required=True)
        if name == "verify":
            p.add_argument("--count", type=int, default=5)
    a = ap.parse_args()
    if hasattr(a, "student") and not a.student.isdigit():
        sys.exit("--student must be your student number (digits only).")
    {"cube": cmd_cube, "run": cmd_run, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    main()
