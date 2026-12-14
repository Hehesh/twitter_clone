\set ON_ERROR_STOP on

BEGIN;

-- Required PostgreSQL extensions

CREATE EXTENSION IF NOT EXISTS rum;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Negative IDs are reserved for locally created records.
-- Positive IDs are retained for imported Twitter records.

CREATE SEQUENCE IF NOT EXISTS local_user_id_seq
    AS BIGINT
    START WITH -1
    INCREMENT BY -1
    MAXVALUE -1
    NO CYCLE;

CREATE SEQUENCE IF NOT EXISTS local_tweet_id_seq
    AS BIGINT
    START WITH -1
    INCREMENT BY -1
    MAXVALUE -1
    NO CYCLE;

-- Users

CREATE TABLE IF NOT EXISTS users (
    id_users BIGINT PRIMARY KEY
        DEFAULT nextval('local_user_id_seq'),

    screen_name TEXT NOT NULL
        CHECK (length(btrim(screen_name)) > 0),

    name TEXT NOT NULL
        CHECK (length(btrim(name)) > 0),

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP
);

-- Case-insensitive uniqueness for usernames.

CREATE UNIQUE INDEX IF NOT EXISTS users_screen_name_idx
    ON users (lower(screen_name));

-- Tweets

CREATE TABLE IF NOT EXISTS tweets (
    id_tweets BIGINT PRIMARY KEY
        DEFAULT nextval('local_tweet_id_seq'),

    id_users BIGINT NOT NULL
        REFERENCES users(id_users),

    text TEXT NOT NULL
        CHECK (length(btrim(text)) > 0),

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    search_vector TSVECTOR
        GENERATED ALWAYS AS (
            to_tsvector('english'::regconfig, text)
        ) STORED
);

-- Task 1: chronological homepage pagination.

CREATE INDEX IF NOT EXISTS tweets_chronological_idx
    ON tweets (created_at DESC, id_tweets DESC);

-- Efficient user-to-tweet lookups.

CREATE INDEX IF NOT EXISTS tweets_user_idx
    ON tweets (id_users);

-- Task 6: ranked full-text search.

CREATE INDEX IF NOT EXISTS tweets_search_rum_idx
    ON tweets USING rum (
        search_vector rum_tsvector_ops
    );

-- Credentials are separate from public user information.
-- Imported users do not have login credentials.

CREATE TABLE IF NOT EXISTS credentials (
    id_users BIGINT PRIMARY KEY
        REFERENCES users(id_users)
        ON DELETE CASCADE,

    password_hash TEXT NOT NULL
        CHECK (length(password_hash) > 0)
);

-- Task 7: vocabulary for spelling suggestions.

CREATE TABLE IF NOT EXISTS search_words (
    word TEXT PRIMARY KEY
        CHECK (length(word) > 0),

    frequency BIGINT NOT NULL DEFAULT 1
        CHECK (frequency > 0)
);

CREATE INDEX IF NOT EXISTS search_words_trgm_idx
    ON search_words USING gist (
        word gist_trgm_ops
    );

-- Restrict spelling candidates to sufficiently common words.
CREATE INDEX IF NOT EXISTS search_words_common_trgm_idx
    ON search_words USING gist (
        word gist_trgm_ops(siglen=64)
    )
    WHERE frequency >= 5;

ALTER SEQUENCE local_user_id_seq
    OWNED BY users.id_users;

ALTER SEQUENCE local_tweet_id_seq
    OWNED BY tweets.id_tweets;

COMMIT;
