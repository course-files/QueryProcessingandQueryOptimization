-- Lab B, step 2: load the 21 CSV files.
-- The CSV files are mounted in the container at /imdb-data (see docker-compose.yml).
-- Format notes: comma-separated, double-quote quoted, backslash as the escape character.
\set ON_ERROR_STOP on
SET search_path TO imdb_schema;
\timing on
COPY aka_name FROM '/imdb-data/aka_name.csv' WITH (FORMAT csv, ESCAPE '\');
COPY aka_title FROM '/imdb-data/aka_title.csv' WITH (FORMAT csv, ESCAPE '\');
COPY cast_info FROM '/imdb-data/cast_info.csv' WITH (FORMAT csv, ESCAPE '\');
COPY char_name FROM '/imdb-data/char_name.csv' WITH (FORMAT csv, ESCAPE '\');
COPY comp_cast_type FROM '/imdb-data/comp_cast_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY company_name FROM '/imdb-data/company_name.csv' WITH (FORMAT csv, ESCAPE '\');
COPY company_type FROM '/imdb-data/company_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY complete_cast FROM '/imdb-data/complete_cast.csv' WITH (FORMAT csv, ESCAPE '\');
COPY info_type FROM '/imdb-data/info_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY keyword FROM '/imdb-data/keyword.csv' WITH (FORMAT csv, ESCAPE '\');
COPY kind_type FROM '/imdb-data/kind_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY link_type FROM '/imdb-data/link_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY movie_companies FROM '/imdb-data/movie_companies.csv' WITH (FORMAT csv, ESCAPE '\');
COPY movie_info_idx FROM '/imdb-data/movie_info_idx.csv' WITH (FORMAT csv, ESCAPE '\');
COPY movie_keyword FROM '/imdb-data/movie_keyword.csv' WITH (FORMAT csv, ESCAPE '\');
COPY movie_link FROM '/imdb-data/movie_link.csv' WITH (FORMAT csv, ESCAPE '\');
COPY name FROM '/imdb-data/name.csv' WITH (FORMAT csv, ESCAPE '\');
COPY role_type FROM '/imdb-data/role_type.csv' WITH (FORMAT csv, ESCAPE '\');
COPY title FROM '/imdb-data/title.csv' WITH (FORMAT csv, ESCAPE '\');
COPY movie_info FROM '/imdb-data/movie_info.csv' WITH (FORMAT csv, ESCAPE '\');
COPY person_info FROM '/imdb-data/person_info.csv' WITH (FORMAT csv, ESCAPE '\');
