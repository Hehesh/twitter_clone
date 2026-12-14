#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-dev}"

case "$MODE" in
    dev)
        COMPOSE=(docker compose -f docker-compose.yml)
        PORT=1131
        DATABASE=twitter_dev
        ;;
    prod)
        COMPOSE=(docker compose -f docker-compose.prod.yml)
        PORT=1132
        DATABASE=twitter_prod
        ;;
    *)
        echo "Usage: $0 [dev|prod]"
        exit 1
        ;;
esac

BASE_URL="http://127.0.0.1:${PORT}"

echo "===== TEST ENVIRONMENT: $MODE ====="

echo "===== VALIDATE CONFIGURATION ====="
"${COMPOSE[@]}" config --quiet

echo "===== BUILD CONTAINERS ====="
"${COMPOSE[@]}" build

echo "===== START CONTAINERS ====="
"${COMPOSE[@]}" up -d --wait --wait-timeout 120

echo "===== TEST HOMEPAGE ====="
curl --fail --silent --show-error \
    --retry 15 --retry-all-errors --retry-delay 2 \
    --max-time 10 \
    "$BASE_URL/" > /dev/null

echo "PASS: Homepage responds successfully"

echo "===== TEST DATABASE CONNECTIVITY ====="

HEALTH=$(curl --fail --silent --show-error \
    --retry 10 --retry-all-errors --retry-delay 2 \
    --max-time 10 \
    "$BASE_URL/health")

echo "$HEALTH" | python3 -c '
import json
import sys

result = json.load(sys.stdin)
expected_database = sys.argv[1]

assert result["status"] == "ok", result
assert result["database"] == expected_database, result

for table in ("users", "tweets", "credentials", "search_words"):
    assert result[f"{table}_ready"] is True, table

print("PASS: Database connectivity and schema")
' "$DATABASE"

echo "===== TEST DATABASE EXTENSIONS AND INDEXES ====="

"${COMPOSE[@]}" exec -T postgres \
    psql -v ON_ERROR_STOP=1 \
    -U twitter -d "$DATABASE" <<'SQL'

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'rum'
    ) THEN
        RAISE EXCEPTION 'RUM extension missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'
    ) THEN
        RAISE EXCEPTION 'pg_trgm extension missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_class AS c
        JOIN pg_am AS a ON c.relam = a.oid
        JOIN pg_index AS i ON i.indexrelid = c.oid
        WHERE c.relname = 'tweets_search_rum_idx'
          AND a.amname = 'rum'
          AND i.indisvalid
    ) THEN
        RAISE EXCEPTION 'Valid RUM index missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_indexes
        WHERE indexname = 'tweets_chronological_idx'
    ) THEN
        RAISE EXCEPTION 'Chronological index missing';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_indexes
        WHERE indexname = 'search_words_trgm_idx'
    ) THEN
        RAISE EXCEPTION 'Trigram index missing';
    END IF;

END
$$;

SQL

echo "PASS: Required extensions and indexes"

echo "===== FINAL CONTAINER STATUS ====="
"${COMPOSE[@]}" ps

echo
echo "======================================"
echo "ALL INFRASTRUCTURE TESTS PASSED: $MODE"
echo "======================================"

