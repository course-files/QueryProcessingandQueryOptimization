# Case 8 (capstone): A routine migration meets the weekly peak

**MIT 8107 Advanced Database Systems (MSc IT), Module 4: Query Processing and Query Optimization**
Topic: workload management and a design capstone. Slides: 117 to 119 (this case), 82 to 83 (observability), 76 (q-error).
Work: individual. Time: about 5 hours including the drill. Marks: 35 (worksheet `submission/case8_worksheet.md`).

## 1. The source, and what is not known

This case is based on GitHub's availability report for May 2026:
<https://github.blog/news-insights/company-news/github-availability-report-may-2026/>. The text below is a paraphrase. Read the section about 4 May 2026 in the original before you start.

What the report states about this incident:

- On 4 May 2026, github.com had a service disruption with elevated latency and a higher rate of failed requests across many customer-facing services.
- At its peak, about **1.3 %** of requests returned a 5xx response, and the average over the incident was about **0.46 %**.
- The trigger was a **routine online schema migration** running against a large, heavily accessed database table. The migration had run for several hours before traffic rose toward the weekly peak. The combined load of the migration and of normal production traffic **saturated the database connection capacity**. The report also mentions query contention on a primary database and timeouts that spread to other services.
- The migration was paused and the dependent services recovered shortly afterwards.
- The safeguards that the report lists: schedule migrations on large, busy tables in low-traffic windows; dynamic throttling that adapts to the live load of the cluster; automatic circuit breakers that pause migrations when latency or connection use crosses a threshold; monitoring of migration pressure (write rate, lock time, connection saturation) so that alerts fire before customers are affected; and a review of the connection-pool headroom while migrations run.

Three cautions.

1. **The report is not fully consistent about time.** Its summary line gives a start of 15:45 UTC and a duration of 55 minutes, while its text gives the disruption as lasting from 15:34 to 16:40 UTC and the total customer impact as about one hour and six minutes. State which one you use, and why.
2. **The report names connection capacity as the saturated resource.** It does not say that the CPU or the locks were saturated. Some teaching materials about this incident list high CPU and elevated lock time as observations. Those are **assumptions made for teaching**, not findings of the report. Mark them as such whenever you use them.
3. **The report does not name the database product or the migration tool.** The drill below runs on PostgreSQL with a hand-written back-fill. It is a model of the interaction, not of GitHub's system.

## 2. The concepts

A database does not only run application queries. It also runs maintenance, schema changes, index builds, statistics collection, vacuum, replication and background jobs, and all of them draw on the same resources: CPU, memory, disk, network, **connections**, locks, cache and replication capacity. A migration that is efficient on its own can be harmful next to production traffic. "Online" means that customers can still be served. It does not mean that the migration costs nothing.

The optimizer is part of the interaction. A large back-fill creates dead rows, changes the statistics of the table and can change the plans of other queries. Read slides 27 and 88 again.

## 3. Before you run anything

Write your predictions in the worksheet (Part A):

1. Which of the three migration modes will finish first, and which will do the most harm to customers?
2. Will the customers notice the migration when traffic is low? Will they notice it at the peak?

## 4. The drill

The drill copies `soko.orders` into its own schema `case8` and back-fills two new columns online, in batches. At the same time a simulated customer workload runs. The customer workload follows a day-like profile: quiet, then a ramp, then the weekly peak. The workload and the migration **share one pool of 8 database connections**, because shared connection capacity is what the report names. Three migration modes are compared:

| Mode | Behaviour |
|---|---|
| `unthrottled` | 4 parallel workers, large batches, no pauses |
| `fixed` | 1 worker, smaller batches, a fixed pause after every batch (a rate limit) |
| `adaptive` | 1 to 4 workers. Every second the controller looks at the latency of the customer workload and at the use of the pool. If latency is above the service level, or the pool is almost full, it halves the number of workers. If latency is clearly below it for two seconds, it adds one worker. If the service level is exceeded for 20 seconds in a row, it opens a circuit breaker and stops. |

Run it:

```text
python cases/case8_migration_vs_workload.py
```

It takes about four minutes. It prints the calibration of your computer (capacity, the peak rate, the service level) and a table with, for each mode, the share of the table that was migrated, the 95th-percentile latency and failed share of the customer requests in the quiet period and in the peak period, and the average use of the connection pool. It writes `cases/results/case8_summary.json`, `case8_timeline.csv` (one row per mode and second, including pool use, waiting locks and migrated rows) and `case8_timeline.png`.

For the capstone you will also run the adaptive mode with settings of your own:

```text
python cases/case8_migration_vs_workload.py --modes adaptive --slo-ms 12 --max-workers 2
```

`--slo-ms` is the customer 95th-percentile latency above which the migration backs off. `--max-workers` is the largest number of migration workers. Keep your own settings and their results.

### Limits of the drill

- One small server, one table of 1.8 million rows, one 45-second profile. The back-fill is made CPU-heavy on purpose so that it lasts as long as the profile. A real back-fill lasts hours.
- Each customer request holds its connection for about 4 ms of simulated application work, so that the pool is the scarce resource. This is an assumption. With lighter requests the pool would never be the bottleneck.
- The numbers move from run to run. Run every mode twice before you compare.
- The drill does not model replication, replicas, or a second region.

## 5. The capstone design

In the worksheet (Part B) you act as the database reliability team and design a production-safe online migration framework for a high-traffic database. The design must contain five sections: pre-migration checks, migration controls, monitoring (at least ten metrics, each with the way to read it in PostgreSQL), automatic safety mechanisms (the conditions to continue, slow down, pause and abort, with numbers), and validation (how you would show that correctness, availability, performance and replication were not damaged). It must also state one new failure mode that your design introduces, and how you tested it. The drill is your test bench: use it, and cite your own results.

## 6. What to hand in

Complete `submission/case8_worksheet.md`: the evidence block, the answers C8.1 to C8.4, the capstone design (D1 to D6) and the final essay (D7). Hand in the worksheet and `cases/results/case8_summary.json` (unchanged, from the run of all three modes). Do not hand in `.env`.
