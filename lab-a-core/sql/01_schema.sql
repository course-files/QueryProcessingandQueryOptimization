-- Lab A, step 1: create the empty Soko schema.
-- Run through psql with:  \i /lab/lab-a-core/sql/01_schema.sql
-- Primary keys and foreign keys are added AFTER the bulk load (02_generate_data.sql),
-- because building an index once is far cheaper than maintaining it row by row.

DROP SCHEMA IF EXISTS soko CASCADE;
CREATE SCHEMA soko;
SET search_path TO soko, public;

CREATE TABLE customers (
    customer_id  integer       NOT NULL,
    full_name    text          NOT NULL,
    email        text          NOT NULL,
    county       text          NOT NULL,
    town         text          NOT NULL,
    signup_date  date          NOT NULL
);

CREATE TABLE products (
    product_id   integer       NOT NULL,
    product_name text          NOT NULL,
    category     text          NOT NULL,
    price        numeric(10,2) NOT NULL
);

CREATE TABLE orders (
    order_id         integer       NOT NULL,
    customer_id      integer       NOT NULL,
    order_date       date          NOT NULL,
    status           text          NOT NULL,
    delivery_county  text          NOT NULL,
    delivery_town    text          NOT NULL,
    total_amount     numeric(10,2) NOT NULL
);

CREATE TABLE order_items (
    order_id    integer       NOT NULL,
    line_no     integer       NOT NULL,
    product_id  integer       NOT NULL,
    quantity    integer       NOT NULL,
    unit_price  numeric(10,2) NOT NULL
);

CREATE TABLE lab_meta (
    student_number text        NOT NULL,
    seed           integer     NOT NULL,
    generated_at   timestamptz NOT NULL DEFAULT now(),
    server_version text        NOT NULL
);

-- The geography lookup used only while generating data. 100 buckets, weighted to match
-- the population of Soko's customers (Nairobi dominates).
CREATE TABLE geo_weights (town text, county text, weight integer, bucket_low integer);
INSERT INTO geo_weights (town, county, weight) VALUES
 ('Westlands','Nairobi',9), ('Kilimani','Nairobi',8), ('Kasarani','Nairobi',7),
 ('Embakasi','Nairobi',7), ('Langata','Nairobi',5),
 ('Nyali','Mombasa',6), ('Likoni','Mombasa',3), ('Changamwe','Mombasa',3),
 ('Thika','Kiambu',6), ('Ruiru','Kiambu',4), ('Kikuyu','Kiambu',3),
 ('Nakuru Town','Nakuru',6), ('Naivasha','Nakuru',3), ('Gilgil','Nakuru',1),
 ('Milimani','Kisumu',4), ('Kondele','Kisumu',3),
 ('Eldoret','Uasin Gishu',6),
 ('Athi River','Machakos',4), ('Machakos Town','Machakos',2),
 ('Kitengela','Kajiado',5), ('Ngong','Kajiado',3),
 ('Kisii Town','Kisii',2);
-- bucket_low is the running total of the weights before each row, in insertion order.
UPDATE geo_weights g SET bucket_low = s.low
FROM (SELECT ctid AS c, COALESCE(SUM(weight) OVER (ORDER BY ctid ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS low
      FROM geo_weights) s
WHERE g.ctid = s.c;
