#!/bin/sh

set -e

if [ "$DATABASE" = "postgres" ]; then
    echo "Waiting for PostgreSQL..."

    until nc -z "${SQL_HOST:-postgres}" "${SQL_PORT:-5432}"; do
        sleep 1
    done

    echo "PostgreSQL is available."
fi

exec "$@"
