# Case 7 worksheet: One dropped index, two thirds of an API

| | |
|---|---|
| **Student number** | |
| **Name** | |
| **Course** | MIT 8107 |
| **Date** | |

> Read `cases/CASE_07_STRIPE_INDEX.md` and Stripe's postmortem first. Write your predictions (Part A) **before** you run the drill.
> Write in your own words. Quote numbers from your own run, not from the case text. Answers of 80 to 250 words are usually enough.
> Total: 25 marks. The marks of each answer are shown in its heading.

## Part A: Predictions (not marked for accuracy, but marked for being made before the run)

P1 (index-dependent request, slowdown when the index is dropped, as a range):

P2 (share of unrelated requests that fail while the index is missing, and why):

## Evidence

One `key: value` per line, numbers without units or thousands separators, times in milliseconds. Copy them from your own run (`cases/results/case7_summary.json`).

```evidence
c7_student_number:
c7_fast_ms:
c7_slow_with_index_ms:
c7_slow_without_index_ms:
c7_old_index_scans_before_drop:
c7_phase_A_unrelated_failed_pct:
c7_phase_B_unrelated_failed_pct:
c7_phase_B_dependent_failed_pct:
c7_phase_B_unrelated_p95_ms:
c7_phase_C_unrelated_failed_pct:
c7_phase_D_unrelated_failed_pct:
c7_rebuild_seconds:
```

## Written answers

### C7.1 Access paths (3 marks)

*Run `EXPLAIN (ANALYZE, BUFFERS)` for the index-dependent query on `case7.orders`, once with the index and once without it (rerun the drill with `--keep`, drop the index yourself, and clean up afterwards with `DROP SCHEMA case7 CASCADE`). Name the access path in each case, the rows read, the buffers touched and the time. Explain why the optimizer chose each path, using the idea of selectivity.*



### C7.2 Cost and time (3 marks)

*Your calibration gives the time of the same request with and without the index. Compute the ratio. Then compare it with the ratio of the optimizer's estimated costs for the two plans. Do they agree? Name one reason why a cost ratio and a time ratio need not be equal. Say at which selectivity the sequential scan would have been the better choice for this table, and what that means for a policy of "always keep an index on every foreign key".*



### C7.3 From latency to outage (4 marks)

*Use the phase table. (a) Explain with numbers why requests that never used the index failed in phase B. (b) State what Little's law (concurrency = arrival rate x time in the system) says about the number of busy workers in phase B compared with phase A, using your own figures. (c) In your drill, the pool of workers and the database CPU saturate at the same time. Name two measurements that would tell the two apart in a real system, and what each would show in the case of worker-pool starvation.*



### C7.4 Recovery (3 marks)

*(a) Why did the failures not stop the moment the degraded mode started? Look at the first seconds of phase C in `case7_timeline.csv`. (b) Your rebuild took the time recorded in `c7_rebuild_seconds`. Estimate the rebuild time for a table 1,000 times larger and state your assumptions. (c) A plain `CREATE INDEX` blocks writes to the table and `CREATE INDEX CONCURRENTLY` does not. Say which you would use during an incident on a payment API that must accept writes, and what it costs you.*



### C7.5 Evidence before dropping an index (4 marks)

*List at least four pieces of evidence that an operator should require before an index is dropped, and where each can be read in PostgreSQL. For `pg_stat_user_indexes.idx_scan`, state two reasons why a value of zero does not prove that an index is unnecessary. (Think about the time since the statistics were reset, about replicas, about rare jobs, and about what an index does apart from being scanned.)*



### C7.6 A safe procedure (4 marks)

*Stripe's tooling turned one intention into two unrelated requests. Write the procedure that you would require instead, as numbered stages. For each stage give the check that must pass before the next stage, and the rollback. Your procedure must make it impossible to drop the old index before the replacement is built and proven, and must not drop on all copies of the data at the same time.*

| Stage | Action | Check that must pass | Rollback |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |

### C7.7 What the analogy does not show (4 marks)

*State three things that the drill cannot tell you about the Stripe incident, and one conclusion that you are nevertheless entitled to draw. Use the limits in the case file and your own observations. Say what a real system would have that the drill lacks (retries, shedding, circuit breakers, timeouts) and how each would change the outcome.*



## Declaration

I did this work myself, on my own database, with my own student number. I used the following help (people, tools, AI assistants), and what I used it for:
