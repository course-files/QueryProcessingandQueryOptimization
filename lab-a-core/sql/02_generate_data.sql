-- Lab A, step 2: generate the Soko dataset for ONE student.
--
-- Run with the student number as a psql variable:
--     psql -v ON_ERROR_STOP=1 -v student_number=123456 -f 02_generate_data.sql
--
-- Every value below is a closed-form function of the seed. There is no random():
-- two runs for the same student number give identical data, and tools/soko_params.py
-- can predict exact counts without a database. Keep the two in step.

\set ON_ERROR_STOP on
SET search_path TO soko, public;
SET synchronous_commit = off;           -- a bulk load does not need a flush per commit

-- seed = student number modulo 1 000 003
SELECT ((:'student_number')::bigint % 1000003)::int AS seed \gset

-- Parameters that differ per student (mirrors tools/soko_params.py: params())
SELECT :seed % 4 + 2        AS returned_pm,
       (:seed % 7) * 5 + 20 AS cancelled_pm,
       10                   AS pending_pm,
       1000 + :seed % 9000  AS hot_customer,
       30 + :seed % 30      AS window_days \gset

TRUNCATE customers, products, orders, order_items, lab_meta;

-- 100 buckets -> town/county, in proportion to the weights
CREATE TEMP TABLE geo_buckets AS
SELECT b AS bucket, g.town, g.county
FROM generate_series(0, 99) AS b
JOIN geo_weights g ON b >= g.bucket_low AND b < g.bucket_low + g.weight;

INSERT INTO lab_meta (student_number, seed, server_version)
VALUES (:'student_number', :seed, current_setting('server_version'));

-- 200 000 customers ---------------------------------------------------------------
INSERT INTO customers
SELECT c.id,
       'Customer ' || c.id,
       'User' || c.id || '@Soko.example.co.ke',          -- deliberately mixed case
       gb.county, gb.town,
       DATE '2023-01-01' + (c.id % 700)
FROM generate_series(1, 200000) AS c(id)
JOIN geo_buckets gb ON gb.bucket = (c.id::bigint * 37 + :seed) % 100
ORDER BY c.id;                                    -- physical order = key order

-- 20 000 products -----------------------------------------------------------------
INSERT INTO products
SELECT p.id,
       'Product ' || p.id,
       (ARRAY['Phones','Fashion','Groceries','Home','Beauty','Electronics',
              'Books','Sports','Toys','Garden','Auto','Office'])[1 + p.id % 12],
       (50 + (p.id::bigint * 97 % 49950) / 10.0)::numeric(10,2)
FROM generate_series(1, 20000) AS p(id);

-- 1 500 000 orders ----------------------------------------------------------------
INSERT INTO orders
SELECT o.order_id,
       o.customer_id,
       DATE '2024-01-01' + ((o.order_id - 1)::bigint * 1065 / 1500000)::int,
       CASE
         WHEN (o.order_id::bigint * 7919 + :seed) % 1000 < :returned_pm                          THEN 'returned'
         WHEN (o.order_id::bigint * 7919 + :seed) % 1000 < :returned_pm + :cancelled_pm          THEN 'cancelled'
         WHEN (o.order_id::bigint * 7919 + :seed) % 1000 < :returned_pm + :cancelled_pm + :pending_pm THEN 'pending'
         ELSE 'delivered'
       END,
       gb.county, gb.town,
       (5 + ((o.order_id::bigint * 104729 + :seed) % 90000) / 100.0)::numeric(10,2)
FROM (
    SELECT i AS order_id,
           CASE WHEN (i::bigint * 31 + :seed) % 100 < 4
                THEN :hot_customer
                ELSE 1 + ((i::bigint * 48271 + :seed) % 200000)::int
           END AS customer_id
    FROM generate_series(1, 1500000) AS i
) o
JOIN geo_buckets gb ON gb.bucket = (o.customer_id::bigint * 37 + :seed) % 100
ORDER BY o.order_id;                              -- physical order = date order (high correlation)

-- about 4.5 million order lines: 1 to 5 per order ------------------------------------
INSERT INTO order_items
SELECT o.order_id, l.line_no, pr.product_id, 1 + (o.order_id + l.line_no * 3) % 4,
       (50 + (pr.product_id::bigint * 97 % 49950) / 10.0)::numeric(10,2)
FROM orders o
CROSS JOIN LATERAL generate_series(1, 1 + (o.order_id::bigint * 13 + :seed)::int % 5) AS l(line_no)
CROSS JOIN LATERAL (SELECT 1 + ((o.order_id::bigint * 7 + l.line_no * 131 + :seed) % 20000)::int AS product_id) pr
ORDER BY o.order_id, l.line_no;

-- Constraints and indexes AFTER the load ---------------------------------------------
ALTER TABLE customers   ADD PRIMARY KEY (customer_id);
ALTER TABLE products    ADD PRIMARY KEY (product_id);
ALTER TABLE orders      ADD PRIMARY KEY (order_id);
ALTER TABLE order_items ADD PRIMARY KEY (order_id, line_no);
ALTER TABLE orders      ADD FOREIGN KEY (customer_id) REFERENCES customers (customer_id);
ALTER TABLE order_items ADD FOREIGN KEY (order_id)    REFERENCES orders (order_id);
ALTER TABLE order_items ADD FOREIGN KEY (product_id)  REFERENCES products (product_id);

DROP TABLE geo_weights;

-- Fresh statistics and a fresh visibility map, so that every student starts from a clean slate.
VACUUM (ANALYZE) customers, products, orders, order_items;

SELECT 'customers' AS table_name, count(*) AS row_count FROM customers
UNION ALL SELECT 'products',    count(*) FROM products
UNION ALL SELECT 'orders',      count(*) FROM orders
UNION ALL SELECT 'order_items', count(*) FROM order_items;
