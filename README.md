# Twitter Clone

CSCI 143 — Final Project

A Flask and PostgreSQL Twitter-style application with
chronological feeds, user authentication, full-text
search and spelling suggestions.

## Requirements

- Docker
- Docker Compose v2
- Python 3
- Bash

## Initialization

Generate the local environment configuration:

    bash scripts/setup_env.sh

The generated environment files contain local credentials
and are excluded from Git.

## Development

Start the development environment:

    docker compose up --build -d

Application:

    http://127.0.0.1:1131/

Database health endpoint:

    http://127.0.0.1:1131/health

Stop the development environment:

    docker compose down

## Production

Start the production environment:

    docker compose -f docker-compose.prod.yml up --build -d

Application:

    http://127.0.0.1:1132/

Stop the production environment:

    docker compose -f docker-compose.prod.yml down

The production configuration uses Gunicorn and Nginx.
It is intended for local coursework evaluation.

## Database

The PostgreSQL schema is defined in:

    services/postgres/schema.sql

It is automatically initialized when a fresh database
volume is created.

The database contains four tables:

- users
- tweets
- credentials
- search_words

Full-text search uses the RUM extension. Spelling
suggestions use the pg_trgm extension.

Development and production use independent persistent
database volumes.

Do not use docker compose down -v unless you intend
to delete the corresponding database.

## Tests

Development infrastructure:

    bash tests/test_infrastructure.sh dev

Production infrastructure:

    bash tests/test_infrastructure.sh prod

GitHub Actions automatically tests both configurations
on pushes and pull requests.

## Implementation status

- Docker infrastructure: implemented
- Database schema: implemented
- Infrastructure tests: implemented
- Test data loading: pending
- Homepage: pending
- Login and logout: pending
- Account creation: pending
- Message creation: pending
- Full-text search: pending
- Spelling suggestions: pending

## Prior coursework

The Docker infrastructure is adapted from the
flask-on-docker assignment. The database design is
adapted from the twitter_postgres_parallel and
twitter_postgres_indexes assignments.
