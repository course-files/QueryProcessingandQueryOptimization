-- Lab A, Part 5: a small, fixed workload. It executes 12 statements.
-- Run it between pg_stat_statements_reset() and your look at pg_stat_statements.
SET search_path TO soko, public;
SELECT count(*) FROM orders WHERE status = 'cancelled';
SELECT count(*) FROM orders WHERE status = 'returned';
SELECT count(*) FROM orders WHERE status = 'pending';
SELECT * FROM customers WHERE customer_id = 100;
SELECT * FROM customers WHERE customer_id = 200;
SELECT * FROM customers WHERE customer_id = 300;
SELECT c.county, sum(o.total_amount) FROM orders o JOIN customers c USING (customer_id) WHERE o.order_date >= DATE '2026-11-01' GROUP BY c.county;
SELECT c.county, sum(o.total_amount) FROM orders o JOIN customers c USING (customer_id) WHERE o.order_date >= DATE '2026-10-01' GROUP BY c.county;
SELECT delivery_town, count(*) FROM orders GROUP BY 1 ORDER BY 2 DESC;
SELECT count(*) FROM order_items WHERE product_id = 77;
SELECT count(*) FROM order_items WHERE product_id = 78;
SELECT avg(total_amount) FROM orders WHERE delivery_town = 'Gilgil';
