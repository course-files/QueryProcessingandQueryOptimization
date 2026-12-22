# Cases 7 and 8: two real incidents, two drills

| | Case 7 | Case 8 |
|---|---|---|
| Incident | Stripe, 8 October 2015: a dropped index | GitHub, 4 May 2026: an online migration at the weekly peak |
| Case file | [`CASE_07_STRIPE_INDEX.md`](CASE_07_STRIPE_INDEX.md) | [`CASE_08_GITHUB_MIGRATION.md`](CASE_08_GITHUB_MIGRATION.md) |
| Drill | `python cases/case7_index_drop.py` (about 2 minutes) | `python cases/case8_migration_vs_workload.py` (about 4 minutes) |
| Worksheet | `submission/case7_worksheet.md` (25 marks) | `submission/case8_worksheet.md` (35 marks) |
| Evidence check | `python tools/check_cases.py --case 7 --student N` | `python tools/check_cases.py --case 8 --student N` |

## Before you start

1. Finish Lab A, Part 0 (the Soko database must exist, because the drills copy `soko.orders`).
2. Create your private settings once: `python tools/make_env.py`, and start the database: `docker compose up -d`.
3. `pip install -r requirements.txt` (the packages for the optional charts are included).

The drills work only in their own schemas (`case7`, `case8`) and remove them when they finish, unless you pass `--keep`. They never change your Lab A tables.

## What the drills are, and are not

They are small models that make a mechanism visible: a dropped index that exhausts a worker pool (Case 7) and a migration that competes with customers for a connection pool (Case 8). They run on one small server. They do not reproduce the systems of Stripe or GitHub, and the numbers they give are not measurements of those systems. Each case file lists the limits that you must keep in mind.

The numbers move from run to run and from computer to computer (Docker on Windows is usually slower than Docker on Linux). Compare patterns, not exact values, and run each drill twice.

## Sources

- Stripe, outage postmortem (2015-10-08 UTC): https://support.stripe.com/questions/outage-postmortem-2015-10-08-utc
- GitHub, availability report: May 2026: https://github.blog/news-insights/company-news/github-availability-report-may-2026/

## Files that the drills write

`cases/results/` holds `case7_summary.json`, `case7_timeline.csv`, `case7_timeline.png` and the same three files for Case 8. They are your evidence: do not edit them.
