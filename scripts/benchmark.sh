#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-prod}"

case "$MODE" in
    dev)
        COMPOSE=(docker compose -f docker-compose.yml)
        DATABASE=twitter_dev
        ;;
    prod)
        COMPOSE=(docker compose -f docker-compose.prod.yml)
        DATABASE=twitter_prod
        ;;
    *)
        echo "Usage: $0 [dev|prod]"
        exit 1
        ;;
esac

"${COMPOSE[@]}" exec -T postgres \
    psql -X -v ON_ERROR_STOP=1 \
    -U twitter -d "$DATABASE" <<'SQL'

\timing on

SET statement_timeout = '120s';

\echo ===== DATASET SIZE =====

SELECT
    (SELECT count(*) FROM users) AS users,
    (SELECT count(*) FROM tweets) AS tweets,
    (SELECT count(*) FROM search_words) AS vocabulary;

\echo ===== HOMEPAGE QUERY =====

EXPLAIN (ANALYZE, BUFFERS)
SELECT
    t.id_tweets,
    t.id_users,
    t.created_at,
    t.text,
    u.screen_name,
    u.name
FROM tweets AS t
JOIN users AS u USING (id_users)
ORDER BY
    t.created_at DESC,
    t.id_tweets DESC
LIMIT 21;

\echo ===== SELECT DEEP PAGINATION CURSOR =====

SELECT
    created_at::TEXT AS cursor_time,
    id_tweets AS cursor_id
FROM tweets
ORDER BY created_at DESC, id_tweets DESC
LIMIT 1
OFFSET 5000
\gset

\echo ===== KEYSET PAGINATION =====

EXPLAIN (ANALYZE, BUFFERS)
SELECT
    t.id_tweets,
    t.id_users,
    t.created_at,
    t.text,
    u.screen_name,
    u.name
FROM tweets AS t
JOIN users AS u USING (id_users)
WHERE (t.created_at, t.id_tweets) <
    (
        :'cursor_time'::TIMESTAMPTZ,
        :'cursor_id'::BIGINT
    )
ORDER BY
    t.created_at DESC,
    t.id_tweets DESC
LIMIT 21;

\echo ===== AUTHENTICATION LOOKUP =====

EXPLAIN (ANALYZE, BUFFERS)
SELECT
    u.id_users,
    u.screen_name,
    c.password_hash
FROM users AS u
JOIN credentials AS c USING (id_users)
WHERE lower(u.screen_name) = lower('demo_user_1');

\echo ===== PURE RUM ORDERED INDEX SCAN =====

EXPLAIN (ANALYZE, BUFFERS)
SELECT
    id_tweets,
    text,
    search_vector <=>
        websearch_to_tsquery('english', 'database')
        AS distance
FROM tweets
WHERE search_vector @@
    websearch_to_tsquery('english', 'database')
ORDER BY
    search_vector <=>
        websearch_to_tsquery('english', 'database')
LIMIT 21;

\echo ===== APPLICATION SEARCH: DATABASE =====

EXPLAIN (ANALYZE, BUFFERS)
WITH ranked AS MATERIALIZED (
    SELECT
        t.id_tweets,
        t.id_users,
        t.created_at,
        t.text,
        t.search_vector <=>
            websearch_to_tsquery(
                'english', 'database'
            ) AS distance
    FROM tweets AS t
    WHERE t.search_vector @@
        websearch_to_tsquery('english', 'database')
    ORDER BY
        t.search_vector <=>
            websearch_to_tsquery(
                'english', 'database'
            ),
        t.id_tweets DESC
    LIMIT 21 OFFSET 0
)
SELECT
    r.id_tweets,
    r.id_users,
    r.created_at,
    r.text,
    r.distance,
    u.screen_name,
    u.name,
    ts_headline(
        'english',
        r.text,
        websearch_to_tsquery(
            'english', 'database'
        ),
        'HighlightAll=true'
    ) AS headline
FROM ranked AS r
JOIN users AS u USING (id_users)
ORDER BY r.distance, r.id_tweets DESC;

\echo ===== APPLICATION SEARCH: COMMON WORD =====

EXPLAIN (ANALYZE, BUFFERS)
WITH ranked AS MATERIALIZED (
    SELECT
        t.id_tweets,
        t.id_users,
        t.created_at,
        t.text,
        t.search_vector <=>
            websearch_to_tsquery(
                'english', 'people'
            ) AS distance
    FROM tweets AS t
    WHERE t.search_vector @@
        websearch_to_tsquery('english', 'people')
    ORDER BY
        t.search_vector <=>
            websearch_to_tsquery(
                'english', 'people'
            ),
        t.id_tweets DESC
    LIMIT 21 OFFSET 0
)
SELECT
    r.id_tweets,
    r.id_users,
    r.created_at,
    r.text,
    r.distance,
    u.screen_name,
    u.name,
    ts_headline(
        'english',
        r.text,
        websearch_to_tsquery(
            'english', 'people'
        ),
        'HighlightAll=true'
    ) AS headline
FROM ranked AS r
JOIN users AS u USING (id_users)
ORDER BY r.distance, r.id_tweets DESC;

\echo ===== TRIGRAM SPELLING LOOKUP =====

EXPLAIN (ANALYZE, BUFFERS)
WITH candidates AS MATERIALIZED (
    SELECT
        word,
        frequency,
        similarity(word, 'databse') AS score
    FROM search_words
    ORDER BY word <-> 'databse'
    LIMIT 10
)
SELECT word, score, frequency
FROM candidates
WHERE score >= 0.30
ORDER BY
    score DESC,
    frequency DESC,
    word ASC
LIMIT 1;

\echo ===== MATCH COUNTS =====

SELECT
    'database' AS query,
    count(*) AS matches
FROM tweets
WHERE search_vector @@
    websearch_to_tsquery('english', 'database')

UNION ALL

SELECT
    'people',
    count(*)
FROM tweets
WHERE search_vector @@
    websearch_to_tsquery('english', 'people');

SQL
