#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-dev}"
SIZE="${2:-small}"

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
        echo "Usage: $0 [dev|prod] [small|full]"
        exit 1
        ;;
esac

case "$SIZE" in
    small)
        USERS=1000
        TWEETS=10000
        ;;
    full)
        USERS=1100000
        TWEETS=2200000
        ;;
    *)
        echo "Usage: $0 [dev|prod] [small|full]"
        exit 1
        ;;
esac

echo "===== DATASET CONFIGURATION ====="
echo "Environment: $MODE"
echo "Dataset: $SIZE"
echo "Target synthetic users: $USERS"
echo "Target synthetic tweets: $TWEETS"

"${COMPOSE[@]}" up -d --wait postgres

"${COMPOSE[@]}" exec -T postgres \
    psql \
    -v ON_ERROR_STOP=1 \
    -v num_users="$USERS" \
    -v num_tweets="$TWEETS" \
    -U twitter \
    -d "$DATABASE" <<'SQL'

\timing on

BEGIN;

\echo ===== GENERATING USERS =====

INSERT INTO users (
    id_users,
    screen_name,
    name,
    created_at
)
SELECT
    -9000000000000000000::BIGINT + i,
    'demo_user_' || i,
    'Demo User ' || i,
    '2018-01-01 00:00:00+00'::TIMESTAMPTZ
        + i * INTERVAL '1 second'
FROM generate_series(1, :num_users) AS s(i)
ON CONFLICT (id_users) DO NOTHING;

\echo ===== GENERATING TWEETS =====

INSERT INTO tweets (
    id_tweets,
    id_users,
    text,
    created_at
)
SELECT
    -9000000000000000000::BIGINT + i,

    -9000000000000000000::BIGINT
        + ((i - 1) % :num_users) + 1,

    (
        ARRAY[
            'PostgreSQL databases support efficient indexing.',
            'Financial markets experience changing volatility.',
            'Python is useful for statistical research.',
            'Machine learning improves forecasting models.',
            'Database performance depends on query design.',
            'Full text search helps discover relevant messages.',
            'Docker containers simplify software deployment.',
            'Economics studies incentives and decision making.',
            'Artificial intelligence is changing technology.',
            'Today is a good day to learn something new.',
            'Quantitative finance combines mathematics and data.',
            'Investors monitor risk and portfolio performance.',
            'Linux provides powerful command line utilities.',
            'Search engines rank documents by relevance.',
            'Climate research uses large scientific datasets.',
            'Music and mathematics share interesting patterns.'
        ]
    )[1 + ((i - 1) % 16)]
        || ' Message ' || i || '.',

    '2020-01-01 00:00:00+00'::TIMESTAMPTZ
        + i * INTERVAL '1 second'

FROM generate_series(1, :num_tweets) AS s(i)

ON CONFLICT (id_tweets) DO NOTHING;

COMMIT;

\echo ===== UPDATING DATABASE STATISTICS =====

ANALYZE users;
ANALYZE tweets;

\echo ===== TABLE COUNTS =====

SELECT 'users' AS table_name, count(*) FROM users
UNION ALL
SELECT 'tweets', count(*) FROM tweets
UNION ALL
SELECT 'credentials', count(*) FROM credentials
UNION ALL
SELECT 'search_words', count(*) FROM search_words;

\echo ===== VERIFY GENERATED DATASET =====

SELECT (
    (
        SELECT count(*)
        FROM users
        WHERE id_users BETWEEN
            -9000000000000000000::BIGINT + 1
            AND -9000000000000000000::BIGINT + :num_users
    ) = :num_users
    AND
    (
        SELECT count(*)
        FROM tweets
        WHERE id_tweets BETWEEN
            -9000000000000000000::BIGINT + 1
            AND -9000000000000000000::BIGINT + :num_tweets
    ) = :num_tweets
) AS dataset_ready
\gset

\if :dataset_ready
    \echo PASS: Required synthetic records exist.
\else
    DO $$
    BEGIN
        RAISE EXCEPTION 'Dataset verification failed';
    END
    $$;
\endif

SQL

echo "===== DATA GENERATION COMPLETE ====="

