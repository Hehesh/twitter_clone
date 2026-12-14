#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")/.."

umask 077

random_secret() {
    python3 -c 'import secrets; print(secrets.token_hex(32))'
}

if [ ! -f .env.dev ]; then
    cat > .env.dev <<ENV
FLASK_APP=project/__init__.py
FLASK_DEBUG=1
DATABASE=postgres
SQL_HOST=postgres
SQL_PORT=5432
DATABASE_URL=postgresql://twitter:twitter_dev@postgres:5432/twitter_dev
SQLALCHEMY_DATABASE_URI=postgresql://twitter:twitter_dev@postgres:5432/twitter_dev
SECRET_KEY=$(random_secret)
ENV
fi

if [ ! -f .env.prod.db ]; then
    cat > .env.prod.db <<ENV
POSTGRES_USER=twitter
POSTGRES_PASSWORD=$(random_secret)
POSTGRES_DB=twitter_prod
ENV
fi

if [ ! -f .env.prod ]; then
    PROD_PASSWORD=$(sed -n 's/^POSTGRES_PASSWORD=//p' .env.prod.db)

    cat > .env.prod <<ENV
FLASK_APP=project/__init__.py
FLASK_DEBUG=0
DATABASE=postgres
SQL_HOST=postgres
SQL_PORT=5432
DATABASE_URL=postgresql://twitter:${PROD_PASSWORD}@postgres:5432/twitter_prod
SQLALCHEMY_DATABASE_URI=postgresql://twitter:${PROD_PASSWORD}@postgres:5432/twitter_prod
SECRET_KEY=$(random_secret)
ENV
fi

echo "Environment configuration complete."
