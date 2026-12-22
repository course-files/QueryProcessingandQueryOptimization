-- Lab B, Part 4: the same query as JOB 6a, but joined in a poor order.
-- This order starts with the two largest tables (cast_info and name) and reaches keyword last.
SET search_path TO imdb_schema;
SET max_parallel_workers_per_gather = 0;
SET join_collapse_limit = 1;

EXPLAIN (ANALYZE, TIMING OFF)
SELECT MIN(k.keyword) AS movie_keyword, MIN(n.name) AS actor_name, MIN(t.title) AS marvel_movie
FROM cast_info AS ci
JOIN name AS n ON n.id = ci.person_id
JOIN title AS t ON t.id = ci.movie_id
JOIN movie_keyword AS mk ON mk.movie_id = t.id
JOIN keyword AS k ON k.id = mk.keyword_id
WHERE k.keyword = 'marvel-cinematic-universe'
  AND n.name LIKE '%Downey%Robert%'
  AND t.production_year > 2010;
