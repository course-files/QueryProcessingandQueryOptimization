-- Lab B, Part 4.3: planning time of a 17-table query (JOB 29a) with and without the genetic optimizer.
-- EXPLAIN without ANALYZE plans the query but does not run it, so only the planning time is measured.
--
-- The query text is read from the benchmark file. Inside the container the repository is at /lab.
-- If you run psql on your own machine instead, start it with  -v jobdir=/path/to/Join-Order-Benchmark-queries
\if :{?jobdir}
\else
\set jobdir /lab/Join-Order-Benchmark-queries
\endif
SET search_path TO imdb_schema;
SET max_parallel_workers_per_gather = 0;
SHOW geqo_threshold;
\set q `sed '/^--/d' :jobdir/29a.sql`

SET geqo = on;
\echo --- geqo = on : run the next statement three times and record the smallest Planning Time
EXPLAIN (SUMMARY ON) :q
\echo --- geqo = off : run the next statement three times and record the smallest Planning Time
SET geqo = off;
EXPLAIN (SUMMARY ON) :q
RESET geqo;
