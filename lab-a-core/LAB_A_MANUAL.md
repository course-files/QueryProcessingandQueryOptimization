# Lab A: Reading and Steering the PostgreSQL Query Optimizer

| | |
|---|---|
| **Duration** | 3 hours in class. Part 0 should be finished **before** you arrive. |
| **Work** | Individual. Your student number generates your own dataset, so your numbers will differ from your classmate's. |
| **Software** | Docker Desktop, a terminal, Git, a text editor, Python 3.10 or later (only for the two tools in `tools/`). |
| **Database** | PostgreSQL 19 in a container (`postgres:19`). Almost everything also runs on PostgreSQL 16, 17 and 18. The few exceptions are marked. |
| **Hand in** | `submission/lab_a_submission.md` and `submission/evidence.json`, committed to your own copy of this repository. |
| **Slides** | Every part names the slides that explain it. Read the matching slides **before** you start the part. |
| **Companion** | [Lab B](../lab-b-msc-extension/LAB_B_MANUAL.md) is the MSc extension. It is not required for BBT 3104. |

## 1. What you will be able to do

By the end of this lab you will be able to:

1. **Read** a PostgreSQL query plan: the order of execution, the estimated and the actual row counts, and the cost.
2. **Explain** an estimate by recomputing it from `pg_stats` and `pg_class`, and **recompute** the cost of a sequential scan by hand.
3. **Choose** between a sequential scan, an index scan, a bitmap scan and an index-only scan, and justify the choice from the selectivity.
4. **Compare** nested loop, hash and merge joins, and **observe** the effect of `work_mem` on a hash join.
5. **Diagnose** a bad estimate (correlated columns, stale statistics) and **repair** it with extended statistics or `ANALYZE`.
6. **Find** the expensive statements of a running system with `pg_stat_statements` and `auto_explain`.
7. **Rewrite** a query so that the optimizer can use an index, and **prove** the improvement with a before and after measurement.

## 2. Rules for this lab

**Rule 1: Predict, then look.** Before every `EXPLAIN` that carries the word **Predict**, write your prediction in your notes. A prediction that turns out wrong teaches you more than a correct one. Marks are never lost for a wrong prediction.

**Rule 2: Run it twice.** The first execution of a query may read from disk, the second reads from memory. Record the time of the **second** run unless a step says otherwise.

**Rule 3: Cost is not time.** The numbers after `cost=` are in abstract units. Do not write "ms" next to them.

**Rule 4: Your numbers will differ from the examples.** The examples in this manual come from a test student. The *shape* of the plan should match yours. The numbers do not have to match.

**Rule 5: Write in your own words.** The written answers (W1 to W10) are marked by a human being, who reads many of them. Short, specific, correct answers score higher than long, vague ones.

**Rule 6: Undo what you change.** Every `SET` in this lab lasts for your session only. Steps that change a setting tell you to `RESET` it. If you are unsure, close `psql` and open it again.

## 3. How the submission works

You keep two kinds of record while you work.

1. **Numbers.** Wherever the manual says **Record**, copy the value into the `evidence` block of `submission/lab_a_submission.md`. The key to use appears in `backticks`. A checking script compares your numbers with values that can be computed from your student number alone. A number that does not agree is reported, and you can fix it before you hand in.
2. **Words.** Wherever the manual says **Write (W1 ... W10)**, answer under the matching heading in the same file.

At the end you run `python tools/collect_evidence.py`. It writes `submission/evidence.json`, which records what is true of **your** database (row counts, your indexes, your statistics objects, and how the optimizer plans six probe queries). You can check your own work at any time:

```bash
python tools/check_submission.py --student 123456
```

Replace `123456` with your student number. The script prints a table of checks. It cannot award marks for your written answers.

| Component | Marks |
|---|---|
| Automatic checks (the `evidence` block and `evidence.json`) | 50 |
| Written answers W1 to W10 (5 marks each) | 50 |
| **Total** | **100** |

---

## Part 0: Set up (15 minutes, before class)

**Slides:** none. This part prepares the environment.

### Step 0.1: Get the repository

```bash
git clone https://github.com/course-files/QueryProcessingandQueryOptimization.git
cd QueryProcessingandQueryOptimization
```

If your forked the repository first, then clone your fork instead.

### Step 0.2: Create your private settings, then start PostgreSQL

The database password is **not** stored in the repository. Create your own random password once. It is written to a file named `.env` that only you can read and that git ignores.

```bash
python tools/make_env.py
python tools/make_env.py --check
```

The second command checks the file and does not print any password. Never commit `.env`, never paste it into a chat or a screenshot, and never include it in your submission. If you lose or damage it, run `python tools/make_env.py --force` and then `docker compose down -v` (this deletes your database, so you must repeat Step 0.3).

```bash
docker compose up -d
docker compose ps
```

Wait until the **STATUS** column shows `healthy`. The first start downloads the image, which can take a few minutes. If the container shows `unhealthy` or exits, run `docker compose logs postgres` and read the last twenty lines before searching for help.

### Step 0.3: Generate your dataset

Replace `123456` with **your own student number** (digits only).

```bash
export MSYS_NO_PATHCONV=1
docker compose exec postgres psql -U student -d soko_lab -v ON_ERROR_STOP=1 -f /lab/lab-a-core/sql/01_schema.sql
docker compose exec postgres psql -U student -d soko_lab -v ON_ERROR_STOP=1 -v student_number=123456 -f /lab/lab-a-core/sql/02_generate_data.sql
```

The second command takes about half a minute and ends with a table of row counts. You should see 200 000 customers, 20 000 products, 1 500 000 orders and 4 500 000 order lines. If you see different counts, stop and ask.

**Windows note.** If a command fails with `$'\r': command not found`, the line endings of a script were converted. All the commands in this lab run SQL files with `psql`, which is not affected. The Python tools are not affected either.

### Step 0.4: Open an interactive session

```text
docker compose exec postgres psql -U student -d soko_lab
```

Everything from here on is typed at the `soko_lab=#` prompt. First prepare the session:

```sql
\pset pager off
\timing on
SET search_path TO soko, public;
SELECT lab_meta.student_number, lab_meta.seed, current_setting('server_version') AS server_version FROM lab_meta;
```

**Record** `student_number` (your student number) and `server_major` (the first number of `server_version`, for example 19).

### About the Soko dataset

Soko is an invented online marketplace that sells to customers across Kenya.

| Table | Rows | Notes |
|---|---|---|
| `customers` | 200 000 | `county` and `town` (each town belongs to exactly one county), a mixed-case `email`. |
| `products` | 20 000 | 12 categories. |
| `orders` | 1 500 000 | Created in date order. `status`, `delivery_county`, `delivery_town`, `total_amount`. One customer is a reseller who places 4 % of all orders. |
| `order_items` | about 4 500 000 | One to five lines per order. |

Only the primary keys exist at the start. Every other index in this lab is one that **you** create.

---

## Part 1: Read a plan, an estimate and a cost (35 minutes)

**Slides:** slides 13 to 15 (reading plans), slides 20 to 21 (statistics and selectivity), slides 17 to 30 (the cost model).

Parallel query makes the first plans harder to read, because every number is per worker. Switch it off for this part:

```sql
SET max_parallel_workers_per_gather = 0;
```

### Step 1.1: The simplest plan

**Predict:** will PostgreSQL read the whole table to find order 750 000?

```sql
EXPLAIN SELECT * FROM orders WHERE order_id = 750000;
```

**Write W1.** Read the plan line by line. State

- (a) which node type was chosen and why that choice is sensible, and
- (b) what each of the four numbers in `(cost=0.43..8.45 rows=1 width=42)` means. Use your own values.

### Step 1.2: Estimate against actual

```sql
EXPLAIN (ANALYZE, BUFFERS) SELECT count(*) FROM orders WHERE status = 'cancelled';
```

Find the `Seq Scan on orders` node.

**Record**
- `estimated_rows_cancelled`: the `rows=` value in the first set of brackets of the scan node (the estimate).
- `actual_rows_cancelled`: the `rows=` value in the second set of brackets (the actual count).
- `rows_removed_by_filter`: the number on the line `Rows Removed by Filter`.

**Check yourself:** `rows_removed_by_filter + actual_rows_cancelled` must equal the number of rows in the table. If it does not, you are reading the wrong node.

### Step 1.3: Where does the estimate come from?

```sql
SELECT reltuples::bigint AS reltuples, relpages FROM pg_class WHERE oid = 'soko.orders'::regclass;

SELECT most_common_vals, most_common_freqs
FROM pg_stats
WHERE schemaname = 'soko' AND tablename = 'orders' AND attname = 'status';
```

`most_common_vals` and `most_common_freqs` are lists in the same order. Find the frequency that belongs to `cancelled`.

**Record**
- `mcv_frequency_cancelled`: the frequency of `cancelled`, as a decimal such as 0.0395.
- `hand_estimate_cancelled`: `reltuples` multiplied by that frequency, rounded to a whole number.
- `q_error_cancelled`: the q-error of your estimate, `max(estimate / actual, actual / estimate)`, from the numbers you recorded in Step 1.2. Round to three decimals.

`hand_estimate_cancelled` should agree with `estimated_rows_cancelled` to within about one percent. If it does not, one of the two came from a different `ANALYZE`.

### Step 1.4: A value the planner has never seen

**Predict:** how many rows will the planner expect for a status that does not exist?

```sql
EXPLAIN SELECT * FROM orders WHERE status = 'refunded';
```

**Record** `estimated_rows_unknown_status`.

**Write W2.** Why does the planner estimate that number, when the true answer is zero? Why does PostgreSQL never estimate zero rows?

### Step 1.5: Recompute a cost by hand

The cost of a sequential scan with one filter condition is

```text
cost = relpages * seq_page_cost + reltuples * cpu_tuple_cost + reltuples * cpu_operator_cost
```

```sql
SHOW seq_page_cost;
SHOW cpu_tuple_cost;
SHOW cpu_operator_cost;
EXPLAIN SELECT * FROM orders WHERE total_amount > 400;
```

Use the `relpages` and `reltuples` from Step 1.3.

**Record**
- `relpages` and `reltuples` (from Step 1.3).
- `hand_cost_seqscan`: your calculation.
- `explain_cost_seqscan`: the **second** number of `cost=a..b` on the `Seq Scan` line.

The two costs should agree to within half a percent.

**Write W3.** The cost is a number without a unit. Explain what it measures, why a cost of 32 901 does not mean 32 901 milliseconds, and name one thing in your hardware that the default costs get wrong.

---

## Part 2: Choose an access path (30 minutes)

**Slides:** slides 36 to 44 (access paths and indexes), slide 48 (what an index costs).

### Step 2.1: No index

**Predict:** `Gilgil` is a small town. About 1 % of orders go there. Will PostgreSQL still read the whole table?

```sql
EXPLAIN (ANALYZE) SELECT * FROM orders WHERE delivery_town = 'Gilgil';
```

**Record** `gilgil_node_before` (the node type, for example `Seq Scan`) and `gilgil_ms_before` (`Execution Time` of the second run).

### Step 2.2: Add an index

```sql
CREATE INDEX orders_town_idx ON orders (delivery_town);
ANALYZE orders;
EXPLAIN (ANALYZE) SELECT * FROM orders WHERE delivery_town = 'Gilgil';
```

**Record** `gilgil_node_after` (the **top** scan node, for example `Bitmap Heap Scan`) and `gilgil_ms_after`.

**Write W4.** The plan uses a *bitmap* scan, not a plain index scan. In three or four sentences explain what a bitmap heap scan does differently from an index scan, and why it suits an index on `delivery_town`. Hint: look at the correlation of `delivery_town` and `order_date` in `pg_stats`.

### Step 2.3: The crossover

An index helps when few rows qualify. Find out where PostgreSQL stops believing that.

```sql
CREATE INDEX orders_status_idx ON orders (status);
ANALYZE orders;
EXPLAIN (ANALYZE) SELECT * FROM orders WHERE status = 'returned';
EXPLAIN (ANALYZE) SELECT * FROM orders WHERE status = 'delivered';
```

**Record** `returned_node` and `delivered_node` (the node that reads the `orders` table in each plan).

### Step 2.4: Index-only scans and the visibility map

```sql
CREATE INDEX orders_customer_cov_idx ON orders (customer_id) INCLUDE (order_date, status);
VACUUM orders;
EXPLAIN (ANALYZE, TIMING OFF) SELECT order_date, status FROM orders WHERE customer_id = 5000;
```

You should see an `Index Only Scan` with `Heap Fetches: 0`. Now change the rows of that customer and look again:

```sql
UPDATE orders SET total_amount = total_amount WHERE customer_id = 5000;
EXPLAIN (ANALYZE, TIMING OFF) SELECT order_date, status FROM orders WHERE customer_id = 5000;
```

**Record** `heap_fetches_after_update`. Then:

```sql
VACUUM orders;
EXPLAIN (ANALYZE, TIMING OFF) SELECT order_date, status FROM orders WHERE customer_id = 5000;
```

**Record** `heap_fetches_after_vacuum`.

### Step 2.5: A partial index

```sql
CREATE INDEX orders_date_idx ON orders (order_date);
CREATE INDEX orders_pending_idx ON orders (order_date) WHERE status = 'pending';
SELECT pg_relation_size('soko.orders_date_idx') AS full_index_bytes,
       pg_relation_size('soko.orders_pending_idx') AS partial_index_bytes;
```

**Record** `full_index_bytes` and `partial_index_bytes`.

**Write W5.** The partial index is a small fraction of the size of the full index. Describe one query that uses it and one query that cannot, and say what you give up when you choose a partial index.

---

## Part 3: Compare join algorithms (25 minutes)

**Slides:** slides 51 to 56 (join algorithms).

### Step 3.1: Nested loop

```sql
EXPLAIN (ANALYZE, TIMING OFF)
SELECT c.full_name, o.order_id, o.total_amount
FROM customers c JOIN orders o ON o.customer_id = c.customer_id
WHERE c.customer_id BETWEEN 5000 AND 5004;
```

**Record** `nested_loop_inner_loops`: the value of `loops=` on the **inner** (second) child of the `Nested Loop`.

### Step 3.2: Hash join and `work_mem`

```sql
SHOW work_mem;
EXPLAIN (ANALYZE, TIMING OFF)
SELECT o.order_id, o.total_amount, c.email
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_date >= DATE '2026-01-01';
```

Find the line `Buckets: ... Batches: ... Memory Usage: ...` under the `Hash` node.

**Record** `hash_batches_4mb`. Now give the join more memory:

```sql
SET work_mem = '64MB';
EXPLAIN (ANALYZE, TIMING OFF)
SELECT o.order_id, o.total_amount, c.email
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_date >= DATE '2026-01-01';
RESET work_mem;
```

**Record** `hash_batches_64mb`. Notice whether the query became faster. The result may surprise you.

### Step 3.3: Force a different algorithm

**Predict:** the planner chose a hash join below. Will a merge join be faster or slower?

```sql
EXPLAIN (ANALYZE, TIMING OFF)
SELECT count(*), sum(oi.quantity * oi.unit_price)
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id;

SET enable_hashjoin = off;
EXPLAIN (ANALYZE, TIMING OFF)
SELECT count(*), sum(oi.quantity * oi.unit_price)
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id;
RESET enable_hashjoin;
```

**Record** `hash_join_ms` and `merge_join_ms` (the `Execution Time` of each, second run), and the **top-level estimated cost** of each plan as `hash_join_cost` and `merge_join_cost`.

**Write W6.** Did the order of the two *costs* match the order of the two *times*? Whatever you observed, explain what it tells you about trusting the cost model, and why `enable_hashjoin = off` belongs in a diagnosis session and not in production.

---

## Part 4: When the estimate is wrong (35 minutes)

**Slides:** slides 73 to 76 (estimation and its failures).

### Step 4.1: A baseline for grouping

```sql
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT delivery_county, delivery_town, count(*) FROM orders GROUP BY 1, 2;
```

**Record** `group_estimate_before`: the `rows=` estimate on the `HashAggregate` line (the number of groups the planner expects). Then count the real groups: it is the `rows=` of the actual in the same brackets, `group_actual`.

### Step 4.2: Correlated predicates

Every town belongs to exactly one county. The planner does not know that. It multiplies the two selectivities as if the columns were independent.

**Predict:** will the estimate be too high or too low?

```sql
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE delivery_county = 'Nairobi' AND delivery_town = 'Westlands';
```

**Record** `corr_estimate_before` and `corr_actual`. Then tell PostgreSQL about the dependency:

```sql
CREATE STATISTICS orders_geo_dep (dependencies) ON delivery_county, delivery_town FROM orders;
ANALYZE orders;
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE delivery_county = 'Nairobi' AND delivery_town = 'Westlands';
```

**Record** `corr_estimate_dependencies`.

### Step 4.3: An impossible combination

Westlands is in Nairobi. A query for Westlands in **Mombasa** can never return a row.

```sql
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE delivery_county = 'Mombasa' AND delivery_town = 'Westlands';
```

**Record** `imp_estimate_dependencies`: the estimate **with** the dependency statistics in place. Now replace the statistics object with a richer one:

```sql
DROP STATISTICS orders_geo_dep;
CREATE STATISTICS orders_geo_stats (mcv, ndistinct) ON delivery_county, delivery_town FROM orders;
ANALYZE orders;
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE delivery_county = 'Mombasa' AND delivery_town = 'Westlands';
```

**Record** `imp_estimate_mcv`. Then repeat Step 4.1 and **record** `group_estimate_after`.

```sql
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT delivery_county, delivery_town, count(*) FROM orders GROUP BY 1, 2;
```

**Write W7.** The dependency statistics fixed the Nairobi and Westlands estimate but did **not** fix the Mombasa and Westlands estimate. The `mcv` statistics did. Explain why, in terms of what each kind of statistics stores. Then say which of the two you would create first on a table you have never seen, and why.

### Step 4.4: Stale statistics after a bulk load

Autovacuum would normally repair this within a minute. Switch it off for this table so that you can see the problem:

```sql
ALTER TABLE orders SET (autovacuum_enabled = false);

INSERT INTO orders
SELECT order_id + 2000000, customer_id, DATE '2026-12-01', 'flash_sale',
       delivery_county, delivery_town, total_amount
FROM orders WHERE order_id <= 300000;
```

A flash sale has just loaded 300 000 orders with a status the planner has never seen.

```sql
EXPLAIN (ANALYZE, TIMING OFF)
SELECT c.county, count(*)
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'flash_sale'
GROUP BY c.county;
```

**Record** `stale_estimate` (the estimate on the scan of `orders`), `stale_actual`, `stale_join_type` (the join node type, for example `Hash Join`) and `stale_ms`. Now repair it:

```sql
ANALYZE orders;
EXPLAIN (ANALYZE, TIMING OFF)
SELECT c.county, count(*)
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'flash_sale'
GROUP BY c.county;
ALTER TABLE orders RESET (autovacuum_enabled);
```

**Record** `fresh_estimate`, `fresh_join_type` and `fresh_ms`. **Leave the 300 000 flash-sale rows in the table.**

**Write W8.** Compare the two plans. Name the join algorithm that the stale plan chose, say why a one-row estimate leads to that choice, and say what a production team should do so that this situation does not wait for the next autovacuum.

---

## Part 5: Observe a live system (15 minutes)

**Slides:** slides 82 to 84 (observation tools).

### Step 5.1: `pg_stat_statements`

```sql
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
SELECT pg_stat_statements_reset();
\i /lab/lab-a-core/sql/05_workload.sql
SET search_path TO soko, public;

SELECT left(query, 72) AS query, calls,
       round(total_exec_time::numeric) AS total_ms,
       round(mean_exec_time::numeric, 1) AS mean_ms
FROM pg_stat_statements
WHERE query ~ '(FROM|JOIN) (orders|customers|order_items)' AND query NOT LIKE '%pg_stat_statements%'
ORDER BY total_exec_time DESC;
```

The script executed 12 statements.

**Record** `workload_distinct_statements` (the number of rows in the result) and `workload_total_calls` (the sum of the `calls` column).

**Write W9.** The statement with the highest `total_ms` is not always the statement with the highest `mean_ms`. Using your own result, say which statement you would optimise first, and why. Then name the one statement that is slow only because an index is missing, and say which index you would create.

### Step 5.2: `auto_explain`

`auto_explain` writes the plan of a statement to the log when it was slow. You can switch it on for one session and have the plans sent to your screen:

```sql
LOAD 'auto_explain';
SET auto_explain.log_min_duration = 0;
SET auto_explain.log_analyze = on;
SET auto_explain.log_buffers = on;
SET client_min_messages = log;
SELECT count(*) FROM customers WHERE county = 'Kisii';
RESET client_min_messages;
SET auto_explain.log_min_duration = -1;
```

Look at what was printed. No answer is recorded for this step, but you need it for W10.

---

## Part 6: Capstone: three support tickets (25 minutes)

**Slides:** slides 44 and 57, slide 77.

Three tickets arrive. For each one you must **measure first**, **diagnose from the plan**, **fix**, and **measure again**.

### Ticket 1: "Customer search by e-mail takes too long"

The application looks customers up with a case-insensitive comparison.

```sql
EXPLAIN (ANALYZE, TIMING OFF)
SELECT * FROM customers WHERE lower(email) = 'user4242@soko.example.co.ke';
```

**Record** `t1_ms_before`. Create the index that makes this query fast, **named `customers_email_lower_idx`**, run `ANALYZE customers`, and run the query again. **Record** `t1_ms_after`.

### Ticket 2: "The inactive customers report never finishes"

The report lists customers with no orders since 1 June 2026. **Set a limit before you run it**, or you may wait a very long time:

```sql
SET statement_timeout = '20s';
EXPLAIN (ANALYZE, TIMING OFF)
SELECT count(*) FROM customers c
WHERE c.customer_id NOT IN (SELECT o.customer_id FROM orders o WHERE o.order_date >= DATE '2026-06-01');
```

If the statement is cancelled, **record** `t2_not_in_result` as `timeout`. If it finishes, record its `Execution Time` in milliseconds as a number. (PostgreSQL 19 can rewrite this query into an anti-join. Earlier versions cannot. Record what you see.)

Rewrite the query so that it finishes quickly, run it, and **record** `t2_rewrite_ms`.

```sql
RESET statement_timeout;
```

**Write W10.** Explain in your own words why the `NOT IN` form can be catastrophic on some versions, what your rewrite does differently, and why the two forms are **not** always equivalent. Then, in one more paragraph, say which of this lab's tools (`EXPLAIN`, `pg_stat_statements`, `auto_explain`, `CREATE STATISTICS`) you would reach for first in your own workplace, and why.

### Ticket 3: "The monthly revenue figure is slow"

```sql
EXPLAIN (ANALYZE, TIMING OFF)
SELECT sum(total_amount) FROM orders
WHERE date_trunc('month', order_date) = DATE '2026-10-01';
```

You created `orders_date_idx` in Step 2.5, yet the plan does not use it. Notice the estimate on the scan: it is far from the actual. **Record** `t3_ms_before`. Rewrite the condition as a range on `order_date` that returns exactly the same October rows, run it, and **record** `t3_ms_after`.

---

## Finish

1. Make sure no setting is left changed: close `psql` with `\q` and reopen it if you used `SET`. The tool below uses its own session.
2. From the repository folder, in a terminal with the virtual environment active:

```text
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
python tools/collect_evidence.py
python tools/check_submission.py --student 123456
```

On Linux and macOS replace the activation line with `source .venv/bin/activate`.

3. Fix anything the checker reports. The checker shows a **hint** for each failed check, not the answer.
4. Commit `submission/lab_a_submission.md` and `submission/evidence.json` and push.

## Troubleshooting

| Symptom | Likely cause and action |
|---|---|
| `docker compose ps` shows `unhealthy` | Port 5444 is in use, or the data volume came from an older run. Run `docker compose down -v` and start again. |
| `psql: error: connection ... failed` inside the container | The container is still starting. Wait 10 seconds. |
| Row counts differ from the ones in Step 0.3 | The generator was interrupted. Run Steps 0.3 again; the schema script drops the old tables. |
| A plan does not look like the example | Check that you ran `SET search_path` and `SET max_parallel_workers_per_gather = 0` in **this** session. |
| `ERROR: canceling statement due to statement timeout` | You set a timeout earlier. Run `RESET statement_timeout;`. |
| An estimate or a time differs from your neighbour's | Expected. The data differ by student number. |
| `check_submission.py` cannot connect, or says that no password is set | It reads your `.env` file (the same one that `docker-compose.yml` uses): host `localhost`, port `5444`. Run `python tools/make_env.py --check`. If you ran `make_env.py --force` after the first start, the old password is still stored in the database volume: run `docker compose down -v`, start again and repeat Step 0.3. |
| `required variable POSTGRES_PASSWORD is missing a value` | You have not created `.env` yet. Run `python tools/make_env.py`. |

## What to read next

Slide 120 summarises the module. The extension lab for MSc students ([Lab B](../lab-b-msc-extension/LAB_B_MANUAL.md)) takes the same ideas to a real, badly correlated dataset.
