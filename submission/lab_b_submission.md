# Lab B submission: Cardinality, Join Order and the Limits of the Optimizer

| | |
|---|---|
| **Student number** | |
| **Name** | |
| **Course** | MIT 8107 |
| **Date** | |

> Fill in the `evidence` block as you work, then answer M1 to M5 in your own words under the headings below.
> Do not delete the headings. Before you commit, run `python tools/check_lab_b.py --student <your number>`.
> Part 5 (plan advice) is written work only. Nothing in it is checked by the script.

## Evidence

One `key: value` per line, numbers without units or thousands separators, times in milliseconds. Lines that start with `#` are ignored.

```evidence
# Part 0
b_student_number:
b_server_major:
imdb_title_rows:
imdb_cast_info_rows:

# Part 1 (the CSV file submission/job_qerror.csv must come from your own run)
job_query:
job_exec_ms:
job_planning_ms:
job_nodes:
job_worst_q_error:
job_worst_node:
job_worst_direction:
job_nodes_q_over_10:

# Part 2
ci_reltuples:
title_reltuples:
ci_movie_id_ndistinct:
title_old_estimate:
join_old_hand:
join_old_explain:
join_old_actual:
join_old_qerror:
join_new_explain:
join_new_actual:
join_new_qerror:

# Part 3
jg_n:
jg_edges:
jg_connected:
jg_ccp:
jg_leftdeep:
jg_chain10_ccp:
jg_clique10_ccp:
geqo_threshold:

# Part 4
order_good_cost:
order_good_ms:
order_bad_cost:
order_bad_ms:
plan29a_geqo_on_ms:
plan29a_geqo_off_ms:

# Part 6 (optional bonus; leave empty if you do not do it)
b6_student_number:
b6_held_out_kind:
b6_cube_cells_join:
b6_cube_total_join:
b6_anchor1_true:
b6_anchor2_true:
b6_anchor3_true:
b6_test_pg_median:
b6_test_pg_p95:
b6_test_a_p95:
b6_test_b_p95:
b6_shift_pg_p95:
b6_shift_a_median:
b6_shift_a_p95:
b6_shift_b_p95:
```

## Written answers

### M1

*Look at the bottom-most node with a q-error above 10. Explain what the optimizer assumed about that predicate or join, what is true in the data, and why the error then grows in the nodes above it. Say whether the optimizer's mistake made the plan slower, faster, or made no difference, and how you can tell.*



### M2

*Two estimates were computed by the same formula, yet one is close and the other is wrong by a factor of about three. Explain why, using the idea of join-crossing correlation. Then say whether `CREATE STATISTICS` on `title` could repair the estimate, and justify your answer. If your answer is no, name the kind of information the optimizer would need instead.*



### M3

*Using your own `jg_ccp` and `n!`, explain why exhaustive dynamic programming is feasible for your query although the number of orderings is astronomical. Say which of the star, chain and clique shapes makes dynamic programming hardest and why. State what PostgreSQL does once the number of relations reaches `geqo_threshold`, and name one consequence for a user.*



### M4

*(a) Does the cost of the two orders in Step 4.1 predict their execution times? Say what the optimizer must know to rank them correctly, and describe a situation in which the order with the lower cost would still be the slower one. (b) Explain what GEQO gives up in exchange for its shorter planning time, and why two executions of the same query may produce different plans.*



### M5

*Compare plan advice with learned cardinality estimators. For each, say what it repairs, what it leaves broken, what can go wrong when the data change, and what you would monitor in production. Say what you saw in Part 5 (b) and (c), or, if you had no PostgreSQL 19 container, what you expect to see and which documentation you used.*



## Part 6 written answers (optional bonus)

Leave these two headings empty if you did not do Part 6. Submit `submission/part6_queries.csv` and `submission/part6_results.json` unchanged.

### B1

*Use your own table of q-errors. State, with numbers, where the learned models beat PostgreSQL and where they do not. Explain the difference between model A and model B on the shifted queries, and what it says about what a query-driven model can and cannot learn. Name one published finding that agrees with what you saw, and one reason why your small model cannot be used to confirm or refute it.*



### B2

*A learned estimator is proposed for a production PostgreSQL service. Name two things you would measure other than the q-error, and explain why the q-error alone can mislead. Describe how the service would detect that the workload has drifted away from the training queries, and what it should do then.*



## Declaration

I did this work myself, on my own database, with my own student number. I used the following help (people, tools, AI assistants), and what I used it for:

