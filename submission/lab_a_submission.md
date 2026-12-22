# Lab A submission: Reading and Steering the PostgreSQL Query Optimizer

| | |
|---|---|
| **Student number** | |
| **Name** | |
| **Course** | MIT 8107 / BBT 3104 |
| **Date** | |

> Fill in the `evidence` block as you work. Copy values exactly as the manual asks.
> Put your answers to W1 to W10 in your own words under the headings below.
> Do not delete the headings. Before you commit, run `python tools/check_submission.py --student <your number>`.

## Evidence

Write one `key: value` per line. Leave a key empty only if you did not reach that step. Lines starting with `#` are ignored.
Node types are written exactly as PostgreSQL prints them, for example `Seq Scan` or `Bitmap Heap Scan`. Times are in milliseconds, numbers without units or thousands separators.

```evidence
# Part 0
student_number:
server_major:

# Part 1
estimated_rows_cancelled:
actual_rows_cancelled:
rows_removed_by_filter:
mcv_frequency_cancelled:
hand_estimate_cancelled:
q_error_cancelled:
estimated_rows_unknown_status:
relpages:
reltuples:
hand_cost_seqscan:
explain_cost_seqscan:

# Part 2
gilgil_node_before:
gilgil_ms_before:
gilgil_node_after:
gilgil_ms_after:
returned_node:
delivered_node:
heap_fetches_after_update:
heap_fetches_after_vacuum:
full_index_bytes:
partial_index_bytes:

# Part 3
nested_loop_inner_loops:
hash_batches_4mb:
hash_batches_64mb:
hash_join_ms:
merge_join_ms:
hash_join_cost:
merge_join_cost:

# Part 4
group_estimate_before:
group_actual:
group_estimate_after:
corr_estimate_before:
corr_actual:
corr_estimate_dependencies:
imp_estimate_dependencies:
imp_estimate_mcv:
stale_estimate:
stale_actual:
stale_join_type:
stale_ms:
fresh_estimate:
fresh_join_type:
fresh_ms:

# Part 5
workload_distinct_statements:
workload_total_calls:

# Part 6
t1_ms_before:
t1_ms_after:
t2_not_in_result:
t2_rewrite_ms:
t3_ms_before:
t3_ms_after:
```

## Written answers

### W1

*Part 1, Step 1.1. (a) The node type chosen for the primary-key lookup and why it is sensible. (b) What each of the four numbers in `(cost=... rows=... width=...)` means.*



### W2

*Part 1, Step 1.4. Why does the planner estimate that number of rows for a status that does not exist, and why does PostgreSQL never estimate zero?*



### W3

*Part 1, Step 1.5. What does cost measure, why is 32 901 not 32 901 milliseconds, and what does the default cost get wrong about your hardware?*



### W4

*Part 2, Step 2.2. What does a bitmap heap scan do differently from an index scan, and why does it suit an index on `delivery_town`?*



### W5

*Part 2, Step 2.5. One query that uses the partial index, one that cannot, and what you give up by choosing a partial index.*



### W6

*Part 3, Step 3.3. Did the order of the two costs match the order of the two times? What does that say about the cost model, and why does `enable_hashjoin = off` not belong in production?*



### W7

*Part 4, Step 4.3. Why did `dependencies` not fix the impossible combination while `mcv` did, and which would you create first on an unfamiliar table?*



### W8

*Part 4, Step 4.4. Which join did the stale plan choose, why does a one-row estimate lead to it, and what should a production team do so that this does not wait for autovacuum?*



### W9

*Part 5, Step 5.1. Which statement would you optimise first and why, and which statement is slow only because an index is missing (which index)?*



### W10

*Part 6, Ticket 2. Why `NOT IN` can be catastrophic, what your rewrite does differently, why the two forms are not always equivalent; then which tool of this lab you would reach for first at work.*


## Declaration

I completed this lab myself on my own dataset. I can explain every answer above.

Signed (type your name): 
