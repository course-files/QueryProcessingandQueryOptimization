#!/usr/bin/env python3
"""
check_lab_b.py - Lab B (MSc extension)

Checks submission/lab_b_submission.md and submission/job_qerror.csv. No database is needed.

    python tools/check_lab_b.py --student 123456
    python tools/check_lab_b.py --student 123456 --summary     (one line, for the marker)

The numbers are compared with
  * the CSV written by your own run of tools/q_error.py (which must belong to your assigned query),
  * values that are fixed by the IMDb data or by your query's join graph,
  * each other (for example, does your hand calculation agree with your own EXPLAIN?).
A failed check prints a hint, never the value you should have recorded.
The five written answers (M1 to M5) are marked by a person.

Part 6 (optional bonus, up to 10 marks) is checked in a separate block when your evidence contains b6_ keys:
    python tools/check_lab_b.py --student 123456 --part6
Its automatic checks are worth 6 of the 10 bonus marks; the written answers B1 and B2 are worth 4 and are marked by a person.
"""
import argparse
import csv
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_submission as cs            # noqa: E402  (parse_evidence, to_num, within)
import join_graph as jg                  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SUB = os.path.join(ROOT, "submission", "lab_b_submission.md")
CSV = os.path.join(ROOT, "submission", "job_qerror.csv")
JOBDIR = os.path.join(ROOT, "Join-Order-Benchmark-queries")

# Facts about the IMDb snapshot (imdb.tgz, 2013 data, as loaded by 02_load_data.sql) and the two join queries of Part 2.
TITLE_ROWS, CAST_INFO_ROWS = 2528312, 36244344
OLD_ACTUAL, NEW_ACTUAL = 587401, 5935230

# Facts of the cube of Part 6 (they follow from the IMDb data, not from the student).
CUBE_CELLS_TITLE, CUBE_CELLS_JOIN = 480, 4616
CUBE_TOTAL_TITLE, CUBE_TOTAL_JOIN = 2456218, 35835117
ANCHORS_TRUE = (58631, 616188, 88953)
HELD_OUT_KIND = 7
P6_CSV = os.path.join(ROOT, "submission", "part6_queries.csv")


def assigned_query(student):
    return f"{int(student) % 33 + 1}a"


def node_type(label):
    return re.split(r" on | using ", label)[0].strip()


def read_csv():
    if not os.path.exists(CSV):
        return None
    with open(CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(ev, rows, student):
    n = lambda k: cs.to_num(ev.get(k))            # noqa: E731
    have = lambda *ks: all(n(k) is not None for k in ks)   # noqa: E731
    L = []

    def add(key, pts, desc, fn, hint):
        try:
            r = fn()
        except Exception:
            r = None
        L.append((key, pts, desc, r, hint))

    q = assigned_query(student)
    try:
        aliases, edges = jg.parse_sql(open(os.path.join(JOBDIR, f"{q}.sql")).read())
        g = jg.analyse(aliases, edges)
    except Exception:
        aliases, g = [], {}
    chain10, clique10 = jg.analyse(*jg.synthetic("chain", 10)), jg.analyse(*jg.synthetic("clique", 10))

    # Part 0
    add("b_student_number", 2, "Student number matches the one you are checked as",
        lambda: (ev.get("b_student_number") == str(student)) if ev.get("b_student_number") else None,
        "Use the digits of your student number only.")
    add("b_server_major", 1, "PostgreSQL major version recorded",
        lambda: 16 <= n("b_server_major") <= 25 if have("b_server_major") else None,
        "Take the first number of server_version.")
    add("imdb_rows", 2, "title and cast_info have the row counts of a complete load",
        lambda: (n("imdb_title_rows") == TITLE_ROWS and n("imdb_cast_info_rows") == CAST_INFO_ROWS)
        if have("imdb_title_rows", "imdb_cast_info_rows") else None,
        "Run SELECT count(*) on both tables again. If they differ, the load was interrupted.")

    # Part 1
    add("job_query", 3, "Your assigned query is (student number mod 33) + 1, variant a",
        lambda: ev.get("job_query", "").lower().replace(".sql", "") == q if ev.get("job_query") else None,
        "Compute your student number modulo 33, add 1, and use the variant a.")
    csv_ok = None
    if rows is not None and aliases:
        used = {re.search(r" on (\w+)", r["node"]).group(1).lower() for r in rows if " on " in r["node"]}
        csv_ok = bool(used) and used <= set(aliases) and len(rows) >= len(aliases)
    add("csv_matches_query", 3, "submission/job_qerror.csv is a profile of your assigned query",
        lambda: csv_ok, "Run q_error.py with --csv submission/job_qerror.csv for your own query.")
    if rows:
        qs = [float(r["q_error"]) for r in rows]
        worst = max(qs)
        worst_rows = [r for r in rows if float(r["q_error"]) >= worst * 0.999]
        add("job_nodes", 1, "Number of nodes agrees with your CSV",
            lambda: n("job_nodes") == len(rows) if have("job_nodes") else None,
            "Count the rows of the table, not the lines of the plan header.")
        add("job_worst_q_error", 2, "Largest q-error agrees with your CSV",
            lambda: cs.within(n("job_worst_q_error"), worst, 0.01) if have("job_worst_q_error") else None,
            "Take the largest value of the q-error column.")
        add("job_worst_node", 2, "Node type of the worst node agrees with your CSV",
            lambda: ev.get("job_worst_node", "").strip().lower() in {node_type(r["node"]).lower() for r in worst_rows}
            if ev.get("job_worst_node") else None,
            "Write the node type only, for example Hash Join or Nested Loop.")
        add("job_worst_direction", 1, "Direction of the worst error agrees with your CSV",
            lambda: ev.get("job_worst_direction", "").strip().lower() in {r["direction"] for r in worst_rows}
            if ev.get("job_worst_direction") else None,
            "under means the optimizer expected fewer rows than it got.")
        add("job_nodes_over_10", 2, "Number of nodes with q-error of 10 or more agrees with your CSV",
            lambda: n("job_nodes_q_over_10") == sum(1 for x in qs if x >= 10) if have("job_nodes_q_over_10") else None,
            "Count the nodes whose q-error is 10 or more.")
        add("job_times", 1, "Execution and planning times recorded and plausible",
            lambda: have("job_exec_ms", "job_planning_ms") and 0 < n("job_planning_ms") < n("job_exec_ms") * 50 + 1000
            and n("job_exec_ms") < 600000, "Take both times from the header line printed by q_error.py.")
    else:
        for k, pts, d in [("job_nodes", 1, "Number of nodes agrees with your CSV"),
                          ("job_worst_q_error", 2, "Largest q-error agrees with your CSV"),
                          ("job_worst_node", 2, "Node type of the worst node agrees with your CSV"),
                          ("job_worst_direction", 1, "Direction of the worst error agrees with your CSV"),
                          ("job_nodes_over_10", 2, "Nodes with q-error of 10 or more agrees with your CSV"),
                          ("job_times", 1, "Execution and planning times recorded and plausible")]:
            L.append((k, pts, d, None, "submission/job_qerror.csv is missing."))

    # Part 2
    add("ci_reltuples", 1, "reltuples of cast_info is close to the table size",
        lambda: cs.within(n("ci_reltuples"), CAST_INFO_ROWS, 0.03) if have("ci_reltuples") else None,
        "Read reltuples from pg_class (the first query of the file).")
    add("title_reltuples", 1, "reltuples of title is close to the table size",
        lambda: cs.within(n("title_reltuples"), TITLE_ROWS, 0.03) if have("title_reltuples") else None,
        "Read reltuples from pg_class (the first query of the file).")
    add("ci_ndistinct", 1, "n_distinct of cast_info.movie_id is plausible",
        lambda: 5e5 <= n("ci_movie_id_ndistinct") <= 1.5e6 if have("ci_movie_id_ndistinct") else None,
        "Record the positive number printed by pg_stats. Negative values are fractions.")
    add("join_old_hand", 3, "Hand estimate follows the formula (rows x rows / larger n_distinct)",
        lambda: cs.within(n("join_old_hand"), n("ci_reltuples") * n("title_old_estimate")
                          / max(n("ci_movie_id_ndistinct"), n("title_reltuples")), 0.03)
        if have("join_old_hand", "ci_reltuples", "title_old_estimate", "ci_movie_id_ndistinct", "title_reltuples") else None,
        "Multiply the two row counts, then divide by the larger of the two n_distinct values (title.id: its row count).")
    add("join_old_agree", 2, "Hand estimate agrees with EXPLAIN (within 10 %)",
        lambda: cs.within(n("join_old_hand"), n("join_old_explain"), 0.10) if have("join_old_hand", "join_old_explain") else None,
        "Read rows= on the Nested Loop node, first set of brackets.")
    add("join_old_actual", 2, "Actual size of the join of old films (exact)",
        lambda: n("join_old_actual") == OLD_ACTUAL if have("join_old_actual") else None,
        "Read rows= in the SECOND set of brackets on the Nested Loop node.")
    add("join_old_qerror", 1, "q-error of the old-films estimate is consistent",
        lambda: cs.within(n("join_old_qerror"), max(n("join_old_explain") / n("join_old_actual"),
                                                     n("join_old_actual") / n("join_old_explain")), 0.03)
        if have("join_old_qerror", "join_old_explain", "join_old_actual") else None,
        "q-error = the larger of estimate / actual and actual / estimate.")
    add("join_new", 2, "Recent films: estimate is close and the actual size is exact",
        lambda: n("join_new_actual") == NEW_ACTUAL and 0.7 <= n("join_new_explain") / NEW_ACTUAL <= 1.4
        if have("join_new_actual", "join_new_explain") else None,
        "Use the third query of the file, films after 2010.")
    add("join_new_qerror", 1, "q-error of the recent-films estimate is consistent",
        lambda: cs.within(n("join_new_qerror"), max(n("join_new_explain") / n("join_new_actual"),
                                                     n("join_new_actual") / n("join_new_explain")), 0.03)
        if have("join_new_qerror", "join_new_explain", "join_new_actual") else None,
        "q-error = the larger of estimate / actual and actual / estimate.")
    add("join_old_over", 1, "The old-films join is over-estimated, as the data predict",
        lambda: n("join_old_explain") > 1.5 * n("join_old_actual") if have("join_old_explain", "join_old_actual") else None,
        "Compare the two numbers again. Which one is larger?")

    # Part 3
    for key, pts, field in [("jg_n", 1, "n"), ("jg_edges", 1, "edges"), ("jg_connected", 1, "connected_sets"),
                            ("jg_ccp", 1, "ccp_pairs"), ("jg_leftdeep", 1, "left_deep_orders")]:
        add(key, pts, f"Join graph of your query: {field.replace('_', ' ')} (exact)",
            (lambda key=key, field=field: n(key) == g[field] if have(key) else None),
            "Run tools/join_graph.py on your assigned query and copy the number.")
    add("jg_synthetic", 2, "Counts of the synthetic chain and clique with 10 relations (exact)",
        lambda: n("jg_chain10_ccp") == chain10["ccp_pairs"] and n("jg_clique10_ccp") == clique10["ccp_pairs"]
        if have("jg_chain10_ccp", "jg_clique10_ccp") else None,
        "Run join_graph.py with --shape chain --n 10, then with --shape clique --n 10.")
    add("geqo_threshold", 1, "geqo_threshold recorded (the server default is 12)",
        lambda: n("geqo_threshold") == 12 if have("geqo_threshold") else None,
        "Run SHOW geqo_threshold.")
    add("plan29a", 2, "Planning with GEQO is shorter than without it",
        lambda: 0 < n("plan29a_geqo_on_ms") < n("plan29a_geqo_off_ms") if have("plan29a_geqo_on_ms", "plan29a_geqo_off_ms") else None,
        "Record the smallest of three planning times for each setting.")

    # Part 4
    add("order_good_faster", 2, "The good order is faster than the bad order",
        lambda: n("order_good_ms") < n("order_bad_ms") if have("order_good_ms", "order_bad_ms") else None,
        "Use the Execution Time of the second run of each file.")
    add("order_cost_ranks", 1, "The cost ranks the two orders the same way as the time",
        lambda: (n("order_good_cost") < n("order_bad_cost")) == (n("order_good_ms") < n("order_bad_ms"))
        if have("order_good_cost", "order_bad_cost", "order_good_ms", "order_bad_ms") else None,
        "Take the cost of the top-most node (the Aggregate), second number.")
    add("order_factor", 2, "The bad order is at least three times slower",
        lambda: n("order_bad_ms") >= 3 * n("order_good_ms") if have("order_good_ms", "order_bad_ms") else None,
        "Did you run each file twice and record the second run?")
    return L


# ------------------------------------------------------------------------------------------------------------------
# Part 6 (optional bonus)
# ------------------------------------------------------------------------------------------------------------------
def _pct(values, p):
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def _qerr(est, true):
    est, true = max(float(est), 1.0), max(float(true), 1.0)
    return max(est / true, true / est)


def read_p6_csv():
    if not os.path.exists(P6_CSV):
        return None
    with open(P6_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_part6(ev, rows, student):
    n = lambda k: cs.to_num(ev.get(k))            # noqa: E731
    have = lambda *ks: all(n(k) is not None for k in ks)   # noqa: E731
    L = []

    def add(key, pts, desc, fn, hint):
        try:
            r = fn()
        except Exception:
            r = None
        L.append((key, pts, desc, r, hint))

    def stat(kind, column, p):
        part = [r for r in rows if r["set"] == kind]
        return _pct([_qerr(r[column], r["true_rows"]) for r in part], p)

    add("b6_student", 1, "The student number of Part 6 is yours",
        lambda: ev.get("b6_student_number") == str(student) if ev.get("b6_student_number") else None,
        "Use the digits of your student number only.")
    add("b6_cube", 2, "The cube has the cells and the total number of rows that the IMDb data give (exact)",
        lambda: n("b6_cube_cells_join") == CUBE_CELLS_JOIN and n("b6_cube_total_join") == CUBE_TOTAL_JOIN
        if have("b6_cube_cells_join", "b6_cube_total_join") else None,
        "Read the last two lines of the output of: python tools/learned_ce.py cube")
    add("b6_anchors", 2, "The three anchor queries have the exact true sizes",
        lambda: tuple(n(k) for k in ("b6_anchor1_true", "b6_anchor2_true", "b6_anchor3_true")) == ANCHORS_TRUE
        if have("b6_anchor1_true", "b6_anchor2_true", "b6_anchor3_true") else None,
        "Take them from the rows of the set 'anchor' in submission/part6_queries.csv. If they differ, the cube is wrong.")
    add("b6_held_out", 1, "The held-out kind is the kind with the most titles",
        lambda: n("b6_held_out_kind") == HELD_OUT_KIND if have("b6_held_out_kind") else None,
        "It is printed by the run, and it is also the kind with the most rows in title.")
    if rows:
        sizes = {k: sum(1 for r in rows if r["set"] == k) for k in ("test", "shift", "anchor")}
        add("b6_csv_complete", 1, "The query file has the expected numbers of rows",
            lambda: sizes["test"] >= 900 and sizes["shift"] >= 500 and sizes["anchor"] == 3,
            "Run python tools/learned_ce.py run again; do not edit the CSV.")
        for key, kind, col, p, desc in [
                ("b6_test_pg_median", "test", "postgres_estimate", 50, "PostgreSQL median q-error on the test queries"),
                ("b6_test_pg_p95", "test", "postgres_estimate", 95, "PostgreSQL 95th-percentile q-error on the test queries"),
                ("b6_test_a_p95", "test", "model_a_estimate", 95, "Model A 95th-percentile q-error on the test queries"),
                ("b6_test_b_p95", "test", "model_b_estimate", 95, "Model B 95th-percentile q-error on the test queries"),
                ("b6_shift_pg_p95", "shift", "postgres_estimate", 95, "PostgreSQL 95th-percentile q-error on the shifted queries"),
                ("b6_shift_a_median", "shift", "model_a_estimate", 50, "Model A median q-error on the shifted queries"),
                ("b6_shift_a_p95", "shift", "model_a_estimate", 95, "Model A 95th-percentile q-error on the shifted queries"),
                ("b6_shift_b_p95", "shift", "model_b_estimate", 95, "Model B 95th-percentile q-error on the shifted queries")]:
            add(key, 1, desc + " agrees with your CSV (within 2 %)",
                (lambda key=key, kind=kind, col=col, p=p: cs.within(n(key), stat(kind, col, p), 0.02) if have(key) else None),
                "Copy the value from the table printed by the run, or recompute it from the CSV.")
    else:
        L.append(("b6_csv", 8, "q-error values agree with your CSV", None, "submission/part6_queries.csv is missing."))
    return L


def answers(text):
    out = {}
    for m in re.finditer(r"^### ([MB]\d)\s*\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M):
        body = re.sub(r"^\*.*?\*\s*$", "", m.group(2), flags=re.M | re.S, count=1)
        out[m.group(1)] = len(re.findall(r"[A-Za-z']+", body))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--student", required=True)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--part6", action="store_true", help="check only the optional Part 6 (bonus)")
    ap.add_argument("--bonus-summary", action="store_true", help="one line for the marker: student,part6_automatic_points_of_6")
    a = ap.parse_args()
    if not re.fullmatch(r"\d{4,10}", a.student):
        sys.exit("--student must be your student number (digits only).")
    if not os.path.exists(SUB):
        sys.exit("submission/lab_b_submission.md not found.")
    text = open(SUB, encoding="utf-8").read()
    ev = cs.parse_evidence(text)
    ans = answers(text)
    if a.part6 or a.bonus_summary:
        p6 = build_part6(ev, read_p6_csv(), a.student)
        total6, got6 = sum(c[1] for c in p6), sum(c[1] for c in p6 if c[3] is True)
        bonus = round(6 * got6 / total6, 1)
        if a.bonus_summary:
            print(f"{a.student},{bonus}")
            return
        print(f"Student {a.student}   Part 6 (optional bonus)\n")
        print(f"{'check':<20}{'pts':>4}  result   description")
        for key, pts, desc, r, hint in p6:
            mark = "PASS" if r is True else ("MISSING" if r is None else "FAIL")
            print(f"{key:<20}{pts:>4}  {mark:<8} {desc}")
            if r is not True:
                print(f"{'':<26}hint: {hint}")
        print(f"\nAutomatic checks: {got6} of {total6} points  ->  {bonus} of 6 bonus marks")
        for k in ("B1", "B2"):
            print(f"Written answer {k}: {ans.get(k, 0)} words (a person marks it; 2 bonus marks each)")
        print("Bonus marks are added by the lecturer. The total mark of Lab B is capped at 100.")
        return
    rows = read_csv()
    checks = build(ev, rows, a.student)
    total = sum(c[1] for c in checks)
    got = sum(c[1] for c in checks if c[3] is True)
    auto = round(40 * got / total, 1)
    short = [k for k in ("M1", "M2", "M3", "M4", "M5") if ans.get(k, 0) < 40]
    if a.summary:
        print(f"{a.student},{auto},{len(checks) - sum(1 for c in checks if c[3] is True)},{';'.join(short)}")
        return
    print(f"Student {a.student}   assigned query {assigned_query(a.student)}\n")
    print(f"{'check':<24}{'pts':>4}  result   description")
    for key, pts, desc, r, hint in checks:
        mark = "PASS" if r is True else ("MISSING" if r is None else "FAIL")
        print(f"{key:<24}{pts:>4}  {mark:<8} {desc}")
        if r is not True:
            print(f"{'':<30}hint: {hint}")
    print(f"\nAutomatic checks: {got} of {total} points  ->  {auto} of 40 marks")
    if short:
        print(f"Written answers with fewer than 40 words (a person will read them anyway): {', '.join(short)}")
    else:
        print("All five written answers have been attempted. A person marks them (60 marks).")


if __name__ == "__main__":
    main()
