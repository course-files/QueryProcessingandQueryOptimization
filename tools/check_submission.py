#!/usr/bin/env python3
"""
check_submission.py - Lab A

Checks submission/lab_a_submission.md and submission/evidence.json against values that follow
from your student number, and against each other. No database is needed.

    python tools/check_submission.py --student 123456
    python tools/check_submission.py --student 123456 --summary     (one line, for the marker)

What it checks
  * the numbers you recorded (exact values where the dataset fixes them, tolerances where
    ANALYZE samples the table, and consistency checks such as "does your hand calculation
    agree with your own EXPLAIN?");
  * what is true of your database (indexes, statistics objects, probe plans);
  * that every written answer has been attempted.

What it cannot check
  * whether your written answers are right. A person marks W1 to W10.

A failed check prints a hint, never the value you should have recorded.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import soko_params as sp                                  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SUB = os.path.join(ROOT, "submission", "lab_a_submission.md")
EVJ = os.path.join(ROOT, "submission", "evidence.json")


# ----------------------------------------------------------------------------------------- parsing
def parse_evidence(text):
    m = re.search(r"```evidence\s*\n(.*?)```", text, re.S)
    if not m:
        sys.exit("No ```evidence block found in the submission file. Did you delete it?")
    out = {}
    for line in m.group(1).splitlines():
        line = line.split("#", 1)[0].strip() if line.lstrip().startswith("#") else line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip().strip("\"'")
        if v != "":
            out[k.strip()] = v
    return out


def parse_answers(text):
    answers = {}
    for m in re.finditer(r"^### (W\d+)\s*\n(.*?)(?=^### |\n## |\Z)", text, re.S | re.M):
        body = re.sub(r"^\*.*?\*\s*$", "", m.group(2), flags=re.M | re.S, count=1)   # drop the italic question
        answers[m.group(1)] = len(re.findall(r"[A-Za-z']+", body))
    return answers


def to_num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "").replace("_", "").replace(" ", "").replace("%", "").replace("ms", ""))
    except ValueError:
        return None


# ----------------------------------------------------------------------------------------- the checks
class Ctx:
    def __init__(self, ev, evj, exp, seed, student):
        self.ev, self.evj, self.exp, self.seed, self.student = ev, evj, exp, seed, student

    def n(self, key):
        return to_num(self.ev.get(key))

    def s(self, key):
        return self.ev.get(key)


def within(x, target, rel):
    return x is not None and abs(x - target) <= rel * max(abs(target), 1e-9)


def build_checks(c):
    e, ev = c.exp, c.ev
    N = e["n_orders"]
    canc = e["orders_by_status"]["cancelled"]
    n5000 = sp.orders_for_customer(c.seed, 5000)
    westlands = e["orders_by_town"]["Westlands"]
    f_county = e["orders_by_county"]["Nairobi"] / N
    f_town = westlands / N
    f_mombasa = e["orders_by_county"]["Mombasa"] / N
    probes = {p["probe"]: p for p in (c.evj or {}).get("probes", [])}
    ix_names = {i["name"] for i in (c.evj or {}).get("indexes", [])}
    stats = (c.evj or {}).get("extended_statistics", [])
    L = []          # (key, points, description, passed, hint)  passed: True / False / None (missing)

    def add(key, pts, desc, fn, hint):
        try:
            r = fn()
        except Exception:
            r = None
        L.append((key, pts, desc, r, hint))

    def have(*keys):
        return all(c.n(k) is not None for k in keys)

    def need(*keys):          # returns None (missing) unless all present, else the callable's boolean
        def wrap(f):
            return (lambda: f() if have(*keys) else None)
        return wrap

    # Part 0
    add("student_number", 2, "Student number matches the one you are checked as",
        lambda: (c.s("student_number") == str(c.student)) if c.s("student_number") else None,
        "Use the digits of your student number only.")
    add("server_major", 2, "PostgreSQL major version recorded",
        lambda: (c.n("server_major") is not None) and 16 <= c.n("server_major") <= 25,
        "Take the first number of server_version, for example 19.")

    # Part 1
    add("actual_rows_cancelled", 2, "Actual rows for status = 'cancelled' (exact for your dataset)",
        lambda: c.n("actual_rows_cancelled") == canc if have("actual_rows_cancelled") else None,
        "Read the second set of brackets (actual ... rows=) on the scan node.")
    add("estimated_rows_cancelled", 1, "Estimate for 'cancelled' is within 15 % of the truth",
        lambda: within(c.n("estimated_rows_cancelled"), canc, 0.15) if have("estimated_rows_cancelled") else None,
        "Use the rows= in the FIRST set of brackets of the scan node, not the Aggregate node.")
    add("rows_removed_by_filter", 2, "Rows Removed by Filter + actual rows = table size",
        lambda: c.n("rows_removed_by_filter") == N - canc if have("rows_removed_by_filter") else None,
        "The two numbers must add up to the number of rows in orders.")
    add("mcv_frequency_cancelled", 1, "Most-common-value frequency of 'cancelled' is plausible",
        lambda: within(c.n("mcv_frequency_cancelled"), canc / N, 0.15) if have("mcv_frequency_cancelled") else None,
        "Find 'cancelled' in most_common_vals and take the frequency at the same position.")
    add("hand_estimate_cancelled", 1, "Hand estimate = reltuples x frequency (arithmetic is right)",
        lambda: within(c.n("hand_estimate_cancelled"), c.n("reltuples") * c.n("mcv_frequency_cancelled"), 0.01)
        if have("hand_estimate_cancelled", "reltuples", "mcv_frequency_cancelled") else None,
        "Multiply reltuples by the frequency you recorded.")
    add("hand_vs_explain", 1, "Hand estimate agrees with EXPLAIN's estimate (within 5 %)",
        lambda: within(c.n("hand_estimate_cancelled"), c.n("estimated_rows_cancelled"), 0.05)
        if have("hand_estimate_cancelled", "estimated_rows_cancelled") else None,
        "Both should come from the same ANALYZE. Did you run ANALYZE between the two steps?")
    add("q_error_cancelled", 1, "q-error is consistent with your estimate and actual",
        lambda: within(c.n("q_error_cancelled"), max(max(c.n("estimated_rows_cancelled"), 1) / max(c.n("actual_rows_cancelled"), 1),
                                                      max(c.n("actual_rows_cancelled"), 1) / max(c.n("estimated_rows_cancelled"), 1)), 0.02)
        if have("q_error_cancelled", "estimated_rows_cancelled", "actual_rows_cancelled") else None,
        "q-error = the larger of estimate/actual and actual/estimate. It is never below 1.")
    add("estimated_rows_unknown_status", 1, "Estimate for an unknown status",
        lambda: c.n("estimated_rows_unknown_status") == 1 if have("estimated_rows_unknown_status") else None,
        "Re-read the rows= value of the plan for status = 'refunded'.")
    add("reltuples", 1, "reltuples is close to the table size",
        lambda: within(c.n("reltuples"), N, 0.01) if have("reltuples") else None,
        "Take reltuples from pg_class at Step 1.3.")
    add("hand_cost", 2, "Hand cost follows the formula and matches EXPLAIN (within 0.5 %)",
        lambda: (within(c.n("hand_cost_seqscan"), c.n("relpages") * 1.0 + c.n("reltuples") * 0.01 + c.n("reltuples") * 0.0025, 0.005)
                 and within(c.n("hand_cost_seqscan"), c.n("explain_cost_seqscan"), 0.005))
        if have("hand_cost_seqscan", "relpages", "reltuples", "explain_cost_seqscan") else None,
        "pages x seq_page_cost + tuples x cpu_tuple_cost + tuples x cpu_operator_cost, with the defaults.")

    # Part 2
    add("gilgil_node_before", 1, "No index: sequential scan", lambda: c.s("gilgil_node_before") == "Seq Scan" if c.s("gilgil_node_before") else None,
        "Write the node type exactly as PostgreSQL prints it.")
    add("gilgil_node_after", 1, "With the index: bitmap or index scan",
        lambda: c.s("gilgil_node_after") in ("Bitmap Heap Scan", "Index Scan") if c.s("gilgil_node_after") else None,
        "Record the top scan node of the plan, not the Bitmap Index Scan below it.")
    add("gilgil_faster", 1, "The indexed plan is faster than the sequential one",
        lambda: c.n("gilgil_ms_after") < c.n("gilgil_ms_before") if have("gilgil_ms_after", "gilgil_ms_before") else None,
        "Use the second run of each query (warm cache).")
    add("returned_node", 1, "A rare status uses the index",
        lambda: c.s("returned_node") in ("Index Scan", "Bitmap Heap Scan") if c.s("returned_node") else None,
        "Record the node that reads the orders table.")
    add("delivered_node", 1, "A common status does not use the index",
        lambda: c.s("delivered_node") == "Seq Scan" if c.s("delivered_node") else None,
        "About 95 % of the rows are 'delivered'.")
    add("heap_fetches_after_update", 2, "Heap Fetches after the UPDATE are non-zero and plausible for customer 5000",
        lambda: n5000 <= c.n("heap_fetches_after_update") <= 3 * n5000 if have("heap_fetches_after_update") else None,
        "Compare with how many orders customer 5000 has. Why can the number exceed it?")
    add("heap_fetches_after_vacuum", 1, "Heap Fetches after VACUUM are zero",
        lambda: c.n("heap_fetches_after_vacuum") == 0 if have("heap_fetches_after_vacuum") else None,
        "VACUUM sets the visibility map.")
    add("partial_index_size", 1, "The partial index is at least 20 times smaller",
        lambda: c.n("partial_index_bytes") * 20 < c.n("full_index_bytes") if have("partial_index_bytes", "full_index_bytes") else None,
        "Use pg_relation_size for both indexes.")
    add("indexes_exist", 1, "The five lab indexes exist in your database",
        lambda: {"orders_town_idx", "orders_status_idx", "orders_customer_cov_idx", "orders_date_idx", "orders_pending_idx"} <= ix_names if c.evj else None,
        "Re-run tools/collect_evidence.py after creating the indexes. Names must match the manual.")

    # Part 3
    add("nested_loop_inner_loops", 1, "Inner side of the nested loop ran once per outer row",
        lambda: c.n("nested_loop_inner_loops") == 5 if have("nested_loop_inner_loops") else None,
        "How many customers did the outer side return?")
    add("hash_batches_4mb", 1, "Hash join needed several batches at 4 MB",
        lambda: c.n("hash_batches_4mb") >= 2 if have("hash_batches_4mb") else None, "Read Batches: under the Hash node.")
    add("hash_batches_64mb", 1, "Hash join fits in memory at 64 MB",
        lambda: c.n("hash_batches_64mb") == 1 if have("hash_batches_64mb") else None, "Did you SET work_mem before the second run?")
    add("join_times_costs", 2, "Times and costs of both joins recorded",
        lambda: all(c.n(k) and c.n(k) > 0 for k in ("hash_join_ms", "merge_join_ms", "hash_join_cost", "merge_join_cost"))
        if have("hash_join_ms", "merge_join_ms", "hash_join_cost", "merge_join_cost") else None,
        "Record the top-level cost (the second number) and the Execution Time of both plans.")

    # Part 4
    add("group_estimate_before", 1, "Group-count estimate before extended statistics",
        lambda: 150 <= c.n("group_estimate_before") <= 250 if have("group_estimate_before") else None,
        "Read rows= on the HashAggregate line. Think: how does the planner combine two columns?")
    add("group_actual", 1, "Actual number of groups",
        lambda: c.n("group_actual") == len(sp.GEOGRAPHY) if have("group_actual") else None, "Read the actual rows= of the HashAggregate.")
    add("group_estimate_after", 1, "Group-count estimate after extended statistics",
        lambda: abs(c.n("group_estimate_after") - len(sp.GEOGRAPHY)) <= 2 if have("group_estimate_after") else None,
        "Did you create the statistics object with ndistinct and run ANALYZE?")
    add("corr_actual", 1, "Actual rows, Westlands in Nairobi (exact)",
        lambda: c.n("corr_actual") == westlands if have("corr_actual") else None, "Read actual rows= on the scan node.")
    add("corr_estimate_before", 1, "Independence estimate is what the formula predicts",
        lambda: within(c.n("corr_estimate_before"), N * f_county * f_town, 0.25) if have("corr_estimate_before") else None,
        "The planner multiplies the two selectivities. What would that give?")
    add("corr_underestimate", 1, "The independence estimate is below the actual",
        lambda: c.n("corr_estimate_before") < c.n("corr_actual") if have("corr_estimate_before", "corr_actual") else None,
        "Correlated predicates are over-counted as rarer than they are.")
    add("corr_estimate_dependencies", 1, "Dependencies statistics bring the estimate within 10 %",
        lambda: within(c.n("corr_estimate_dependencies"), c.n("corr_actual"), 0.10) if have("corr_estimate_dependencies", "corr_actual") else None,
        "Run ANALYZE after CREATE STATISTICS.")
    add("imp_estimate_dependencies", 1, "Dependencies statistics still over-estimate the impossible combination",
        lambda: c.n("imp_estimate_dependencies") >= 1000 if have("imp_estimate_dependencies") else None,
        "This is the surprising result that W7 asks about.")
    add("imp_estimate_mcv", 1, "MCV statistics give an estimate of at most 5 rows",
        lambda: c.n("imp_estimate_mcv") <= 5 if have("imp_estimate_mcv") else None,
        "Did the new statistics object include mcv, and did you ANALYZE?")
    add("stale_estimate", 1, "Stale estimate for the new status is tiny",
        lambda: c.n("stale_estimate") <= 10 if have("stale_estimate") else None, "Take rows= from the scan of orders.")
    add("stale_actual", 1, "Stale actual rows (exact)",
        lambda: c.n("stale_actual") == 300000 if have("stale_actual") else None, "Take actual rows= from the same node.")
    add("stale_join_type", 1, "Stale plan chose a nested loop",
        lambda: c.s("stale_join_type") == "Nested Loop" if c.s("stale_join_type") else None, "Record the join node type.")
    add("fresh_join_type", 1, "Fresh plan no longer uses a nested loop",
        lambda: c.s("fresh_join_type") in ("Hash Join", "Merge Join") if c.s("fresh_join_type") else None, "Did you run ANALYZE orders?")
    add("fresh_estimate", 1, "Fresh estimate is within 15 % of the truth",
        lambda: within(c.n("fresh_estimate"), 300000, 0.15) if have("fresh_estimate") else None, "Take rows= from the scan of orders.")

    # Part 5
    add("workload_distinct", 1, "Distinct normalised statements",
        lambda: c.n("workload_distinct_statements") == 6 if have("workload_distinct_statements") else None,
        "pg_stat_statements replaces constants with $1. How many different shapes remain?")
    add("workload_calls", 1, "Total calls of the workload",
        lambda: c.n("workload_total_calls") == 12 if have("workload_total_calls") else None, "Sum the calls column.")

    # Part 6
    add("t1_speedup", 1, "Ticket 1 is at least 5 times faster",
        lambda: c.n("t1_ms_before") >= 5 * c.n("t1_ms_after") if have("t1_ms_before", "t1_ms_after") else None,
        "Create an index on the expression, not on the column.")
    add("t1_index", 1, "The e-mail expression index exists, with the required name",
        lambda: any(i["name"] == "customers_email_lower_idx" and "lower" in i["definition"].lower() for i in c.evj["indexes"]) if c.evj else None,
        "Name it customers_email_lower_idx and run tools/collect_evidence.py again.")
    add("t2_rewrite", 1, "Ticket 2 rewrite finishes in under 5 seconds",
        lambda: c.n("t2_rewrite_ms") < 5000 if have("t2_rewrite_ms") else None, "Consider NOT EXISTS.")
    add("t3_speedup", 1, "Ticket 3 is at least 5 times faster",
        lambda: c.n("t3_ms_before") >= 5 * c.n("t3_ms_after") if have("t3_ms_before", "t3_ms_after") else None,
        "Rewrite the predicate so that the column stands alone on one side.")

    # evidence.json
    if c.evj:
        add("ev_seed", 1, "evidence.json was generated from your student number",
            lambda: c.evj.get("seed") == c.seed and str(c.evj.get("student_number")) == str(c.student), "Regenerate the data with your own number.")
        add("ev_counts", 2, "Row counts, status counts and busiest customer match your dataset",
            lambda: (c.evj["counts"]["customers"] == e["n_customers"] and c.evj["counts"]["order_items"] == e["n_items"]
                     and c.evj["counts"]["orders"] == N + c.evj["flash_sale_rows"]
                     and {k: v for k, v in c.evj["orders_by_status"].items() if k != "flash_sale"} == e["orders_by_status"]
                     and c.evj["busiest_customer"]["orders"] == e["hot_customer_orders"]),
            "Your tables do not match the generator. Rebuild them with Part 0.")
        add("ev_flash", 1, "The 300 000 flash-sale rows are still in the table",
            lambda: c.evj["flash_sale_rows"] == 300000, "Step 4.4 asks you to leave them.")
        add("ev_stats_object", 1, "Statistics object orders_geo_stats with mcv and ndistinct",
            lambda: any(s["name"] == "orders_geo_stats" and "m" in s["kinds"] and "d" in s["kinds"] for s in stats),
            "CREATE STATISTICS orders_geo_stats (mcv, ndistinct) ON ... then ANALYZE.")
        add("ev_probe_impossible", 1, "Probe: impossible combination estimated at 5 rows or fewer",
            lambda: probes["westlands_in_mombasa"]["estimated_rows"] <= 5, "The mcv statistics must exist and ANALYZE must have run.")
        add("ev_probe_groups", 1, "Probe: group count estimated correctly",
            lambda: abs(probes["group_by_geography"]["estimated_rows"] - len(sp.GEOGRAPHY)) <= 2, "ndistinct statistics plus ANALYZE.")
        add("ev_probe_october", 1, "Probe: October revenue range query uses an index",
            lambda: probes["october_revenue"]["focus_node"] in ("Index Scan", "Bitmap Heap Scan", "Index Only Scan"),
            "orders_date_idx must exist and the table must have fresh statistics.")
        add("ev_probe_email", 1, "Probe: e-mail lookup uses an index",
            lambda: probes["email_lookup"]["focus_node"] in ("Index Scan", "Bitmap Heap Scan"), "See Ticket 1.")
        add("ev_probe_flash", 1, "Probe: flash-sale estimate is within a factor of 2",
            lambda: probes["flash_sale_count"]["q_error"] <= 2, "Run ANALYZE orders after loading.")
    else:
        L.append(("evidence.json", 12, "submission/evidence.json is missing", None, "Run python tools/collect_evidence.py"))
    return L


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--student", required=True, help="your student number (digits only)")
    ap.add_argument("--submission", default=SUB)
    ap.add_argument("--evidence", default=EVJ)
    ap.add_argument("--summary", action="store_true", help="print one comma-separated line")
    a = ap.parse_args()

    try:
        seed = sp.seed_from_student_number(a.student)
    except ValueError as err:
        sys.exit(str(err))
    exp = sp.expected(seed)
    text = open(a.submission, encoding="utf-8").read()
    ev = parse_evidence(text)
    evj = json.load(open(a.evidence, encoding="utf-8")) if os.path.exists(a.evidence) else None
    checks = build_checks(Ctx(ev, evj, exp, seed, a.student))
    answers = parse_answers(text)

    total = sum(p for _, p, _, _, _ in checks)
    got = sum(p for _, p, _, r, _ in checks if r is True)
    auto = round(50 * got / total, 1) if total else 0.0
    short = [w for w in (f"W{i}" for i in range(1, 11)) if answers.get(w, 0) < 40]

    if a.summary:
        print(f"{a.student},{auto},{len(checks) - sum(1 for c in checks if c[3] is True)},{';'.join(short)}")
        return

    print(f"Student {a.student}   seed {seed}\n")
    print(f"{'check':<28}{'pts':>4}  result   description")
    for key, pts, desc, r, hint in checks:
        mark = {True: "PASS", False: "FAIL", None: "MISSING"}[r]
        print(f"{key:<28}{pts:>4}  {mark:<8} {desc}")
        if r is not True:
            print(f"{'':<34}hint: {hint}")
    print(f"\nAutomatic checks: {got} of {total} points  ->  {auto} of 50 marks")
    if short:
        print(f"Written answers with fewer than 40 words (a person will read them anyway): {', '.join(short)}")
    else:
        print("All ten written answers have been attempted. A person marks them (50 marks).")


if __name__ == "__main__":
    main()
