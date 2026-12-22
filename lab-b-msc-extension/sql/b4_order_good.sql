-- Lab B, Part 4: the same query as JOB 6a, with the join order written out by hand.
-- With join_collapse_limit = 1 the planner keeps the order of the explicit JOINs exactly as written.
-- This order starts with the most selective table (keyword, one row) and works outwards.
SET search_path TO imdb_schema;
SET max_parallel_workers_per_gather = 0;
SET join_collapse_limit = 1;

EXPLAIN (ANALYZE, TIMING OFF)
SELECT MIN(k.keyword) AS movie_keyword, MIN(n.name) AS actor_name, MIN(t.title) AS marvel_movie
FROM keyword AS k
JOIN movie_keyword AS mk ON k.id = mk.keyword_id
JOIN title AS t ON t.id = mk.movie_id
JOIN cast_info AS ci ON ci.movie_id = t.id
JOIN name AS n ON n.id = ci.person_id
WHERE k.keyword = 'marvel-cinematic-universe'
  AND n.name LIKE '%Downey%Robert%'
  AND t.production_year > 2010;
