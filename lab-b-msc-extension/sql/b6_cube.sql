-- Lab B, Part 6: the "cube" that gives exact cardinalities without running the joins.
--
-- ce_cube_join   counts, for every (kind_id, production_year, role_id), the rows of  title JOIN cast_info.
-- ce_cube_title  counts, for every (kind_id, production_year), the rows of title.
--
-- With these two small tables, the true result size of any query of the form
--     title [JOIN cast_info]  WHERE kind_id IN (...) AND production_year BETWEEN a AND b [AND role_id IN (...)]
-- is a sum over a few thousand rows. That is what makes it possible to label thousands of training queries in seconds.
-- Rows with a NULL production_year are left out on purpose: every query of Part 6 has a year predicate, which
-- removes them anyway.
SET search_path TO imdb_schema;

DROP TABLE IF EXISTS ce_cube_join;
DROP TABLE IF EXISTS ce_cube_title;

CREATE TABLE ce_cube_title AS
SELECT kind_id, production_year, count(*)::bigint AS n
FROM title
WHERE production_year IS NOT NULL
GROUP BY kind_id, production_year;

CREATE TABLE ce_cube_join AS
SELECT t.kind_id, t.production_year, ci.role_id, count(*)::bigint AS n
FROM title t
JOIN cast_info ci ON ci.movie_id = t.id
WHERE t.production_year IS NOT NULL
GROUP BY t.kind_id, t.production_year, ci.role_id;

ALTER TABLE ce_cube_title ADD PRIMARY KEY (kind_id, production_year);
ALTER TABLE ce_cube_join  ADD PRIMARY KEY (kind_id, production_year, role_id);
ANALYZE ce_cube_title;
ANALYZE ce_cube_join;

SELECT 'ce_cube_title' AS "table", count(*) AS cells, sum(n) AS total_rows FROM ce_cube_title
UNION ALL
SELECT 'ce_cube_join', count(*), sum(n) FROM ce_cube_join;
