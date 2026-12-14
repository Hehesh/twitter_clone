#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-dev}"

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
    psql -v ON_ERROR_STOP=1 \
    -U twitter -d "$DATABASE" <<'SQL'

\timing on

BEGIN;

\echo ===== REBUILDING SEARCH VOCABULARY =====

TRUNCATE search_words;

INSERT INTO search_words (word, frequency)
SELECT
    word,
    nentry::BIGINT
FROM ts_stat(
    'SELECT to_tsvector(''simple'', text) FROM tweets'
)
WHERE char_length(word) BETWEEN 2 AND 40
  AND word ~ '^[a-z]+$';

COMMIT;

ANALYZE search_words;

\echo ===== VOCABULARY SIZE =====

SELECT count(*) AS vocabulary_size
FROM search_words;

\echo ===== MOST FREQUENT WORDS =====

SELECT word, frequency
FROM search_words
ORDER BY frequency DESC, word
LIMIT 20;

\echo ===== TEST SPELLING SUGGESTIONS =====

SELECT
    word,
    frequency,
    round(similarity(word, 'databse')::NUMERIC, 3)
        AS similarity_score
FROM search_words
WHERE word % 'databse'
ORDER BY word <-> 'databse'
LIMIT 5;

SQL

