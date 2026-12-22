# Case 7: One dropped index, two thirds of an API

**MIT 8107 Advanced Database Systems (MSc IT), Module 4: Query Processing and Query Optimization**
Topic: access paths and database operations. Slides: 35 to 48 (access paths and indexes), 81 to 89 (operating the optimizer), and 90 to 92 (this case).
Work: individual. Time: about 3 hours including the drill. Marks: 25 (worksheet `submission/case7_worksheet.md`).

## 1. The source, and what is not known

This case is based on the public postmortem that Stripe published for its outage of 8 October 2015 (UTC):
<https://support.stripe.com/questions/outage-postmortem-2015-10-08-utc>. The text below is a paraphrase. Read the original before you start.

Two limits matter for everything that follows.

1. **The postmortem does not name the database product.** It speaks of "a database index operation". Nothing in this case may therefore be attributed to PostgreSQL in Stripe's system. The drill in Section 5 runs on PostgreSQL and is an **analogy** of the mechanism, not a replica of Stripe's system.
2. **Some details come from the report only in outline.** Where the report gives a number, it is stated here. Where it does not, this case says so.

## 2. What happened

A developer who worked on the performance of the API asked for an existing index to be replaced by another one. The internal tooling turned this one intention into **two separate change requests**: add the new index, and remove the old one. The two requests did not record that the removal depended on the addition.

About a day later a database operator worked through the queue of changes. The old index appeared there as unnecessary, and the operator followed the normal procedure for removing unused indexes: the index was removed from **all database replicas at the same time**.

Some API requests relied on that index. Without it they became slow, then timed out. The slow requests used up the pool of workers that serves the API, so almost every endpoint became slow or failed, including endpoints that never used the index. The dashboard, which depends on the API, went down with it. In total, the report states, about **two thirds of all API operations failed** during roughly **90 minutes** of increasingly degraded availability.

Timeline (UTC, from the report):

| Time | Event |
|---|---|
| 6 October, 21:30 | The change is requested. The tooling files it as two requests. |
| 8 October, 00:06 | The operator removes the old index from all replicas at once. |
| 00:08 | The on-call engineer is paged and responds. |
| 00:10 | The team connects the slowdown to the removed index. |
| 00:17 | The team starts rebuilding the index. |
| 00:24 | The team estimates that the rebuild will take more than an hour and starts parallel recovery work. |
| 01:30 | Availability starts to recover after one team changes the API so that no code path uses the missing index. The API runs in a "slightly degraded state". |
| 01:45 | The index build finishes and all services return to normal. |

Factors that the report names as contributing:

- The developer and the operator did not talk to each other. They communicated through the tooling, which was poorly designed.
- The tooling did not show why the removal was requested, that it depended on the creation of another index, or that the index was critical to API traffic.
- The operator had no way to check whether the index had been used by queries recently.
- Removing the index from the primary and from the replicas at the same time made a rollback impossible and forced a slow rebuild.
- The code change that avoided the missing index saved only minutes, because new code had to be written and deployed.

The report does not list detailed remediation steps. It says that the team would work on preventing a repeat, on detecting such incidents sooner and on recovering faster.

## 3. Why this is a query-processing case

The same SQL text can run with very different physical strategies. The optimizer chooses among access paths (sequential scan, index scan, bitmap scan, index-only scan) by comparing estimated costs. When an index disappears, the cheapest access path disappears with it, and the optimizer picks the next best one. **Nothing is wrong with the query.** Its result is still correct. Only its cost has changed, and the cost of one request type has become the availability of every request type.

Read slides 36 to 39 again before the drill. You will need them to explain the numbers.

## 4. Before you run anything

Write your predictions in the worksheet (Part A). Do not change them afterwards.

1. By what factor will the index-dependent request slow down when the index is dropped? (Give a range.)
2. What share of the requests that never used the index will fail while the index is missing? Explain your reasoning in two sentences.

## 5. The drill

The drill copies `soko.orders` (from Lab A) into its own schema `case7`, so it never touches your Lab A tables. It then runs a stream of requests against a pool of 8 connections, in four phases:

| Phase | What happens |
|---|---|
| A. Baseline | The index exists. |
| B. The incident | The old index is dropped, with no replacement. |
| C. Degraded mode | The application stops using the slow path and answers those requests without data, while the index is rebuilt. |
| D. Recovered | The new index exists. |

Run it:

```text
python cases/case7_index_drop.py
```

It takes about two minutes, prints a calibration of your own computer, the evidence that an operator could have read before the drop (`pg_stat_user_indexes`), and a table per phase. It writes `cases/results/case7_summary.json`, `case7_timeline.csv` and, if `matplotlib` is installed, `case7_timeline.png`. Run it twice. The percentages move a little; the pattern does not.

Read these things in the output:

- the three calibration times (an unrelated request, the index-dependent request with the index, the same request without it);
- `scans since start` for the old index before the drop;
- for each phase, the failed share and the 95th-percentile latency of the **unrelated** requests and of the **index-dependent** requests;
- the length of the rebuild, and how the failures behave in the first seconds of phase C (the queue of waiting requests does not disappear at once).

### Limits of the drill

- The table has 1.8 million rows. The rebuild takes seconds here and took more than an hour at Stripe. Do not read the length of phase C as realistic.
- The application is a simple thread pool. It has no retries, no load shedding and no circuit breaker, which real systems have.
- The drill machine has two cores for the database and for the load generator together, so the database CPU and the worker pool saturate at the same time. In a real system they can saturate separately, and telling them apart is part of question C7.3.
- One run on one computer is not a measurement of Stripe, of PostgreSQL in general, or of your hardware in general.

## 6. What to hand in

Complete `submission/case7_worksheet.md`: the evidence block, the answers C7.1 to C7.7 and the declaration. Hand in the worksheet and `cases/results/case7_summary.json` (unchanged). Do not hand in `.env`.
