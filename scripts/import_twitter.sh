#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

SOURCE="${SOURCE_CONTAINER:-twitter_postgres_indexes-pg_normalized_batch-1}"
MODE="${1:-prod}"
USER_LIMIT="${2:-4000000}"
TWEET_LIMIT="${3:-3000000}"

if ! [[ "$USER_LIMIT" =~ ^[1-9][0-9]*$ ]] ||
   ! [[ "$TWEET_LIMIT" =~ ^[1-9][0-9]*$ ]]; then
    echo "Row limits must be positive integers."
    exit 1
fi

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
        echo "Usage: $0 [dev|prod] [user_limit] [tweet_limit]"
        exit 1
        ;;
esac

umask 077

WORKDIR=$(mktemp -d)
TARGET=""
REMOTE_DIR=""

cleanup() {
    if [ -n "$TARGET" ] && [ -n "$REMOTE_DIR" ]; then
        docker exec "$TARGET" \
            rm -rf -- "$REMOTE_DIR" || true
    fi

    rm -rf -- "$WORKDIR"
}

trap cleanup EXIT

echo "===== IMPORT CONFIGURATION ====="
echo "Source container: $SOURCE"
echo "Target environment: $MODE"
echo "User extraction limit: $USER_LIMIT"
echo "Tweet extraction limit: $TWEET_LIMIT"

docker inspect \
    --format '{{.State.Running}}' "$SOURCE" \
    | grep -qx true

"${COMPOSE[@]}" up -d --wait postgres

TARGET=$("${COMPOSE[@]}" ps -q postgres)

REMOTE_DIR=$(docker exec "$TARGET" mktemp -d)

echo "===== EXTRACTING SOURCE USERS ====="

time docker exec "$SOURCE" \
    psql -X -q -v ON_ERROR_STOP=1 \
    -U postgres -d postgres \
    -c "
        COPY (
            SELECT
                id_users,
                screen_name,
                name,
                created_at,
                updated_at
            FROM users
            WHERE id_users > 0
            LIMIT $USER_LIMIT
        ) TO STDOUT WITH CSV
    " > "$WORKDIR/users.csv"

echo "===== EXTRACTING SOURCE TWEETS ====="

time docker exec "$SOURCE" \
    psql -X -q -v ON_ERROR_STOP=1 \
    -U postgres -d postgres \
    -c "
        COPY (
            SELECT
                id_tweets,
                id_users,
                text,
                created_at
            FROM tweets
            WHERE id_tweets > 0
              AND id_users > 0
              AND text IS NOT NULL
              AND length(btrim(text)) > 0
              AND created_at IS NOT NULL
              AND isfinite(created_at)
            LIMIT $TWEET_LIMIT
        ) TO STDOUT WITH CSV
    " > "$WORKDIR/tweets.csv"

echo "===== EXTRACTED FILE SIZES ====="

du -h "$WORKDIR/"*.csv

echo "===== TRANSFERRING CSV FILES ====="

docker cp \
    "$WORKDIR/users.csv" \
    "$TARGET:$REMOTE_DIR/users.csv"

docker cp \
    "$WORKDIR/tweets.csv" \
    "$TARGET:$REMOTE_DIR/tweets.csv"

echo "===== IMPORTING INTO POSTGRESQL ====="

{
    cat <<'SQL'

\timing on

BEGIN;

SET LOCAL work_mem = '256MB';

CREATE TEMP TABLE staging_users (
    id_users BIGINT,
    screen_name TEXT,
    name TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
) ON COMMIT DROP;

CREATE TEMP TABLE staging_tweets (
    id_tweets BIGINT,
    id_users BIGINT,
    text TEXT,
    created_at TIMESTAMPTZ
) ON COMMIT DROP;

\echo ===== COPYING RAW DATA INTO STAGING =====

SQL

    printf "\\\\copy staging_users FROM '%s/users.csv' WITH CSV\n" \
        "$REMOTE_DIR"

    printf "\\\\copy staging_tweets FROM '%s/tweets.csv' WITH CSV\n" \
        "$REMOTE_DIR"

    cat <<'SQL'

\echo ===== DEDUPLICATING TWEETS =====

CREATE TEMP TABLE clean_tweets
ON COMMIT DROP AS

SELECT DISTINCT ON (id_tweets)
    id_tweets,
    id_users,
    text,
    created_at
FROM staging_tweets
ORDER BY
    id_tweets,
    created_at DESC,
    id_users,
    text;

CREATE UNIQUE INDEX ON clean_tweets (id_tweets);

ANALYZE clean_tweets;

\echo ===== DEDUPLICATING SOURCE USERS =====

CREATE TEMP TABLE clean_users
ON COMMIT DROP AS

SELECT DISTINCT ON (id_users)
    id_users,
    NULLIF(btrim(screen_name), '') AS screen_name,
    NULLIF(btrim(name), '') AS name,
    CASE
        WHEN isfinite(created_at) THEN created_at
        ELSE NULL
    END AS created_at
FROM staging_users
ORDER BY
    id_users,
    (screen_name IS NOT NULL) DESC,
    (created_at IS NOT NULL) DESC,
    updated_at DESC NULLS LAST,
    screen_name,
    name;

CREATE UNIQUE INDEX ON clean_users (id_users);

ANALYZE clean_users;

\echo ===== IDENTIFYING ALL TWEET AUTHORS =====

CREATE TEMP TABLE tweet_authors
ON COMMIT DROP AS

SELECT
    id_users,
    min(created_at) AS first_observed
FROM clean_tweets
GROUP BY id_users;

CREATE UNIQUE INDEX ON tweet_authors (id_users);

ANALYZE tweet_authors;

\echo ===== INSERTING HISTORICAL USERS =====

WITH combined AS (
    SELECT
        COALESCE(u.id_users, a.id_users) AS id_users,
        u.screen_name,
        u.name,
        COALESCE(
            u.created_at,
            a.first_observed,
            '1970-01-01 00:00:00+00'::TIMESTAMPTZ
        ) AS created_at
    FROM clean_users AS u
    FULL OUTER JOIN tweet_authors AS a
        USING (id_users)
),
normalized AS (
    SELECT
        *,
        CASE
            WHEN screen_name ~ '^[A-Za-z0-9_]+$'
            THEN screen_name
            ELSE NULL
        END AS valid_screen_name
    FROM combined
),
ranked AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY lower(valid_screen_name)
            ORDER BY id_users
        ) AS username_rank
    FROM normalized
)
INSERT INTO users (
    id_users,
    screen_name,
    name,
    created_at
)
SELECT
    r.id_users,

    CASE
        WHEN r.valid_screen_name IS NOT NULL
         AND r.username_rank = 1
         AND NOT EXISTS (
             SELECT 1
             FROM users AS existing
             WHERE lower(existing.screen_name)
                 = lower(r.valid_screen_name)
               AND existing.id_users <> r.id_users
         )
        THEN r.valid_screen_name
        ELSE 'historical:' || r.id_users
    END,

    COALESCE(
        r.name,
        r.screen_name,
        'Historical User ' || r.id_users
    ),

    r.created_at

FROM ranked AS r
ORDER BY r.id_users

ON CONFLICT (id_users) DO NOTHING;

\echo ===== INSERTING HISTORICAL TWEETS =====

INSERT INTO tweets (
    id_tweets,
    id_users,
    text,
    created_at
)
SELECT
    id_tweets,
    id_users,
    text,
    created_at
FROM clean_tweets
ORDER BY created_at, id_tweets

ON CONFLICT (id_tweets) DO NOTHING;

\echo ===== VERIFYING HISTORICAL ROW COUNTS =====

SELECT
    (
        SELECT count(*)
        FROM users
        WHERE id_users > 0
    ) AS historical_users,

    (
        SELECT count(*)
        FROM tweets
        WHERE id_tweets > 0
    ) AS historical_tweets;

DO $$
BEGIN

    IF (
        SELECT count(*)
        FROM users
        WHERE id_users > 0
    ) < 1000000 THEN
        RAISE EXCEPTION
            'Fewer than one million historical users';
    END IF;

    IF (
        SELECT count(*)
        FROM tweets
        WHERE id_tweets > 0
    ) < 1000000 THEN
        RAISE EXCEPTION
            'Fewer than one million historical tweets';
    END IF;

END
$$;

COMMIT;

\echo ===== UPDATING TABLE STATISTICS =====

ANALYZE users;
ANALYZE tweets;

\echo ===== FINAL TABLE COUNTS =====

SELECT 'users' AS table_name, count(*) FROM users
UNION ALL
SELECT 'tweets', count(*) FROM tweets
UNION ALL
SELECT 'credentials', count(*) FROM credentials
UNION ALL
SELECT 'search_words', count(*) FROM search_words;

SQL

} | "${COMPOSE[@]}" exec -T postgres \
    psql -X -v ON_ERROR_STOP=1 \
    -U twitter -d "$DATABASE"

echo "===== HISTORICAL IMPORT COMPLETE ====="
