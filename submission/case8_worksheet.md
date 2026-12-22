# Case 8 worksheet (capstone): A routine migration meets the weekly peak

| | |
|---|---|
| **Student number** | |
| **Name** | |
| **Course** | MIT 8107 |
| **Date** | |

> Read `cases/CASE_08_GITHUB_MIGRATION.md` and the section on 4 May 2026 of GitHub's May 2026 availability report first.
> Write your predictions (Part A) **before** you run the drill. Total: 35 marks (Part B has 25 of them).
> Write in your own words. Quote numbers from your own runs. Mark every assumption as an assumption.

## Part A: Diagnosis (10 marks)

P1 (which mode finishes first, which does the most harm):

P2 (is the migration noticed when traffic is low, and at the peak):

## Evidence

One `key: value` per line, numbers without units or thousands separators, times in milliseconds. Copy them from `cases/results/case8_summary.json`, from the run of all three modes.

```evidence
c8_student_number:
c8_peak_rate_per_s:
c8_baseline_p95_ms:
c8_unthrottled_migrated_pct:
c8_unthrottled_quiet_p95_ms:
c8_unthrottled_peak_p95_ms:
c8_unthrottled_peak_failed_pct:
c8_fixed_migrated_pct:
c8_fixed_peak_p95_ms:
c8_fixed_peak_failed_pct:
c8_adaptive_migrated_pct:
c8_adaptive_peak_p95_ms:
c8_adaptive_peak_failed_pct:
c8_adaptive_backoffs:
```

### C8.1 Which resource saturated? (3 marks)

*Use `case8_timeline.csv` (columns `pool_in_use`, `lock_waiters`, `customers_p95_ms`, `customers_failed`). For the unthrottled mode, state what the pool use and the number of waiting locks were at the moment the customer latency started to rise, and what that says about the resource that was exhausted. Name one measurement that would show CPU saturation and one that would show lock contention, and what you would expect in each case. Say what this has to do with the way GitHub's report describes its incident.*



### C8.2 Online is not free (3 marks)

*Fill a table of the three modes with: share migrated, customer p95 and failed share at the peak. Explain why the unthrottled mode, which finished first, is not the best one, why the fixed mode is safe but not a solution, and what the adaptive mode gave up in exchange for its safety. If your two runs of a mode disagreed, say by how much.*



### C8.3 The report and the teaching case (2 marks)

*GitHub's report names connection capacity as the saturated resource. The teaching case file lists high CPU and elevated lock time as observations. Say which of the two is evidence and which is an assumption, and what you can and cannot conclude about the real incident from each. Say which start time and duration you use for the incident (the report gives two versions), and why.*



### C8.4 Why only at the peak, and the optimizer (2 marks)

*Explain why the incident appeared only when traffic rose, although the migration had run for hours without harm. Then name two ways in which a large online back-fill can change the plans of other queries on the same table (use the module's ideas of statistics, dead rows and cost) and one way to detect that it has.*



## Part B: Capstone design (25 marks)

You are the database reliability team. Design a production-safe online migration framework for a high-traffic PostgreSQL database. Where a number is required, justify it from your own drill results or say that it is an assumption.

### D1 Pre-migration checks (3 marks)

*At least six checks, each with the query or tool that performs it and the threshold at which the migration must not start. Cover table size, current traffic, connection use, replication health, lock activity and spare capacity.*



### D2 Migration controls (4 marks)

*Maximum resource use (including the share of the connection pool the migration may hold), batch size, rate limit, timeouts per batch, pause and resume, and the rollback strategy. State what happens to a batch that is half done when the migration is stopped.*



### D3 Monitoring (4 marks)

*At least ten metrics. For each: the name, where it is read in PostgreSQL (view or function), the sampling interval, and why it matters for the migration. Include at least one metric of each kind: customer latency, connection use, lock waits, write volume or WAL, replication lag, and dead rows or vacuum.*

| # | Metric | Source in PostgreSQL | Interval | Why it matters |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |
| 8 | | | | |
| 9 | | | | |
| 10 | | | | |

### D4 Automatic safety mechanisms (4 marks)

*Define, with numbers, the conditions under which the migration continues, slows down, pauses and aborts. Include hysteresis (a different threshold for resuming than for pausing) and say why it is needed. State who is notified when it aborts, and what must be true before it may be restarted.*

| State | Condition (with thresholds) | Action |
|---|---|---|
| Continue | | |
| Slow down | | |
| Pause | | |
| Abort | | |

### D5 Validation (3 marks)

*How you would show, after the migration, that it did not damage: correctness (rows, values, constraints), availability, performance (including the plans of the ten most expensive queries of the table), and replication. Say which of these checks can run during the migration and which only after it.*



### D6 Test of your design, and the failure mode it introduces (4 marks)

*Run the adaptive mode with at least two settings of your own (`--slo-ms`, `--max-workers`) and report the results in a table next to the default run. State which setting you would choose and why. Then name one new failure mode that your controller introduces (for example oscillation, starvation of the migration, a controller that sees stale or noisy data, or a threshold that is wrong for another workload) and show, with your results or with an argument, how you would detect it.*

| Setting | Migrated (%) | Customer p95 at the peak (ms) | Failed at the peak (%) | Back-offs |
|---|---|---|---|---|
| default | | | | |
| | | | | |
| | | | | |



### D7 Final essay (3 marks)

*"Is database performance a property of the query, the database, the application, or the workload?" Answer in 300 to 450 words. Use at least two of the three incidents of this module (Case 7, Case 8 and one of the earlier cases or labs) and one source from the reading list. Take a position, say what would change your mind, and do not simply list the four.*



## Declaration

I did this work myself, on my own database, with my own student number. I used the following help (people, tools, AI assistants), and what I used it for:
