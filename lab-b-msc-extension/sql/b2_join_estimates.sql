-- Lab B, Part 2: how does PostgreSQL estimate the size of a join?
-- Run in psql, connected to the imdb database.
SET search_path TO imdb_schema;
SET max_parallel_workers_per_gather = 0;     -- keeps every row count in the plan a plain total

-- 2.1  The inputs of the formula
SELECT c.reltuples::bigint AS ci_reltuples, t.reltuples::bigint AS title_reltuples
FROM pg_class c, pg_class t
WHERE c.relname = 'cast_info' AND t.relname = 'title';

SELECT tablename, attname, n_distinct
FROM pg_stats
WHERE schemaname = 'imdb_schema'
  AND ((tablename = 'cast_info' AND attname = 'movie_id') OR (tablename = 'title' AND attname = 'id'));

-- 2.2  Old films: production_year < 1930
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM cast_info ci JOIN title t ON t.id = ci.movie_id WHERE t.production_year < 1930;

-- 2.3  Recent films: production_year > 2010
EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM cast_info ci JOIN title t ON t.id = ci.movie_id WHERE t.production_year > 2010;

-- 2.4  How many cast rows does a film have, on average, over ALL films in the title table?
SELECT round(count(*)::numeric / (SELECT count(*) FROM title), 1) AS cast_rows_per_film FROM cast_info;
