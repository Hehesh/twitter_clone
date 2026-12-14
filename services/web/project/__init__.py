from flask import Flask, jsonify

from project.db import get_db, close_db


app = Flask(__name__)
app.config.from_object("project.config.Config")

app.teardown_appcontext(close_db)


@app.route("/")
def home():
    return jsonify(
        application="Twitter Clone",
        status="running",
    )


@app.route("/health")
def health():
    with get_db().cursor() as cursor:
        cursor.execute("""
            SELECT
                current_database() AS database,
                to_regclass('public.users') IS NOT NULL
                    AS users_ready,
                to_regclass('public.tweets') IS NOT NULL
                    AS tweets_ready,
                to_regclass('public.credentials') IS NOT NULL
                    AS credentials_ready,
                to_regclass('public.search_words') IS NOT NULL
                    AS search_words_ready
        """)

        result = dict(cursor.fetchone())

    ready = all(
        result[key]
        for key in (
            "users_ready",
            "tweets_ready",
            "credentials_ready",
            "search_words_ready",
        )
    )

    result["status"] = "ok" if ready else "error"

    return jsonify(result), 200 if ready else 503
