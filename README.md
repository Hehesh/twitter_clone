# Twitter Clone

[![Docker Infrastructure Tests](https://github.com/Hehesh/twitter_clone/actions/workflows/ci.yml/badge.svg)](https://github.com/Hehesh/twitter_clone/actions/workflows/ci.yml)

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


## Test data

Generate a small reproducible development dataset
containing 1,000 synthetic users and 10,000 tweets:

    bash scripts/seed_demo.sh dev small

Generate the spelling-suggestion vocabulary:

    bash scripts/build_vocabulary.sh dev

Generate a full-scale synthetic dataset containing
1.1 million users and 2.2 million tweets:

    bash scripts/seed_demo.sh prod full
    bash scripts/build_vocabulary.sh prod

The full-scale dataset is intended for final performance
testing. Do not load it during routine development.

Synthetic test records are generated locally and do not
require downloading historical Twitter data.

The data generator does not delete existing records.
The vocabulary script rebuilds the spelling dictionary
from the current messages.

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
- Test data loading: implemented
- Homepage: implemented
- Login and logout: implemented
- Account creation: implemented
- Message creation: implemented
- Full-text search: implemented
- Spelling suggestions: implemented

## Prior coursework

The Docker infrastructure is adapted from the
flask-on-docker assignment. The database design is
adapted from the twitter_postgres_parallel and
twitter_postgres_indexes assignments.
