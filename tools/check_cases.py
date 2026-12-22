#!/usr/bin/env python3
"""
check_cases.py - Cases 7 and 8 (evidence blocks only)

    python tools/check_cases.py --case 7 --student 123456
    python tools/check_cases.py --case 8 --student 123456

Compares the numbers in the evidence block of your worksheet with the result files that the drills wrote
(cases/results/case7_summary.json and case8_summary.json), and checks that the numbers are consistent with each other.
It gives NO marks. The worksheets are marked by a person with a rubric. Its purpose is to catch a typing error, or numbers
that do not come from a run.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_submission as cs            # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def checks7(ev, r, student):
    n = lambda k: cs.to_num(ev.get(k))       # noqa: E731
    ph = r["phases"]
    A, B, C, D = ph["A baseline"], ph["B index dropped"], ph["C degraded mode"], ph["D recovered"]
    same = [("c7_fast_ms", r["calibration"]["fast_ms"], 0.02), ("c7_slow_with_index_ms", r["calibration"]["slow_with_index_ms"], 0.02),
            ("c7_slow_without_index_ms", r["calibration"]["slow_without_index_ms"], 0.02),
            ("c7_phase_A_unrelated_failed_pct", A["unrelated"]["failed_pct"], 0.05),
            ("c7_phase_B_unrelated_failed_pct", B["unrelated"]["failed_pct"], 0.02),
            ("c7_phase_B_dependent_failed_pct", B["dependent"]["failed_pct"], 0.02),
            ("c7_phase_B_unrelated_p95_ms", B["unrelated"]["p95_ms"], 0.02),
            ("c7_phase_C_unrelated_failed_pct", C["unrelated"]["failed_pct"], 0.02),
            ("c7_phase_D_unrelated_failed_pct", D["unrelated"]["failed_pct"], 0.05),
            ("c7_rebuild_seconds", r["rebuild_seconds"], 0.02)]
    out = [("student number", ev.get("c7_student_number") == str(student), "Use the digits of your student number only.")]
    for key, value, tol in same:
        got = n(key)
        ok = got is not None and (abs(got - value) <= max(tol * abs(value), 0.15))
        out.append((key + " agrees with case7_summary.json", ok, "Copy the value from the JSON file of your own run."))
    scans = r.get("old_index_scans_before_drop")
    out.append(("c7_old_index_scans_before_drop", n("c7_old_index_scans_before_drop") == scans if scans is not None else None,
                "Copy it from the printed evidence of the drill, or from the JSON file."))
    out.append(("the incident hurt unrelated requests more than the baseline",
                (n("c7_phase_B_unrelated_failed_pct") or 0) > (n("c7_phase_A_unrelated_failed_pct") or 0) + 10,
                "If your drop did not harm unrelated requests, re-run the drill and say so in C7.7."))
    out.append(("the slow request is slower without the index",
                (n("c7_slow_without_index_ms") or 0) > 3 * (n("c7_slow_with_index_ms") or 1e9),
                "Check the calibration lines of the output."))
    return out


def checks8(ev, r, student):
    n = lambda k: cs.to_num(ev.get(k))       # noqa: E731
    by = {m["mode"]: m for m in r["modes"]}
    out = [("student number", ev.get("c8_student_number") == str(student), "Use the digits of your student number only."),
           ("all three modes were run", set(by) >= {"unthrottled", "fixed", "adaptive"},
            "Run the drill without --modes so that the three modes are in one file.")]
    if set(by) >= {"unthrottled", "fixed", "adaptive"}:
        pairs = [("c8_peak_rate_per_s", r["calibration"]["peak_rate_per_s"]), ("c8_baseline_p95_ms", r["calibration"]["baseline_p95_ms"])]
        for mode in ("unthrottled", "fixed", "adaptive"):
            m = by[mode]
            pairs += [("c8_%s_migrated_pct" % mode, m["migrated_pct"]), ("c8_%s_peak_p95_ms" % mode, m["peak_period"]["p95_ms"]),
                      ("c8_%s_peak_failed_pct" % mode, m["peak_period"]["failed_pct"])]
        pairs += [("c8_unthrottled_quiet_p95_ms", by["unthrottled"]["quiet_period"]["p95_ms"]),
                  ("c8_adaptive_backoffs", by["adaptive"]["pause_events"])]
        for key, value in pairs:
            got = n(key)
            ok = got is not None and value is not None and abs(got - value) <= max(0.02 * abs(value), 0.15)
            out.append((key + " agrees with case8_summary.json", ok, "Copy the value from the JSON file of your own run."))
        out.append(("the unthrottled migration finished before the others",
                    by["unthrottled"]["migrated_pct"] >= max(by["fixed"]["migrated_pct"], by["adaptive"]["migrated_pct"]),
                    "This is a property of the run, not of your typing. Discuss it in C8.2 if it is not true."))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", required=True, choices=["7", "8"])
    ap.add_argument("--student", required=True)
    a = ap.parse_args()
    ws = os.path.join(ROOT, "submission", "case%s_worksheet.md" % a.case)
    res = os.path.join(ROOT, "cases", "results", "case%s_summary.json" % a.case)
    for path in (ws, res):
        if not os.path.exists(path):
            sys.exit("Missing file: " + os.path.relpath(path, ROOT))
    ev = cs.parse_evidence(open(ws, encoding="utf-8").read())
    rows = (checks7 if a.case == "7" else checks8)(ev, load(res), a.student)
    bad = 0
    for desc, ok, hint in rows:
        mark = "PASS" if ok is True else ("MISSING" if ok is None else "FAIL")
        print("%-8s %s" % (mark, desc))
        if ok is not True:
            print("         hint: " + hint)
            bad += 1
    print("\n%d of %d evidence checks passed. No marks are given by this script; a person marks the worksheet." % (len(rows) - bad, len(rows)))


if __name__ == "__main__":
    main()
