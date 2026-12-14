from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from project.db import get_db, close_db
from project.feed import get_feed


app = Flask(__name__)
app.config.from_object("project.config.Config")

app.teardown_appcontext(close_db)


@app.route("/")
def home():
    try:
        tweets, newer_url, older_url = get_feed()
    except (ValueError, OverflowError):
        return redirect(url_for("home"))

    if not tweets and request.args.get("direction"):
        return redirect(url_for("home"))

    return render_template(
        "index.html",
        tweets=tweets,
        newer_url=newer_url,
        older_url=older_url,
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


@app.context_processor
def navigation_context():
    return {
        "available_routes": app.view_functions.keys()
    }


from project.auth import register_auth

register_auth(app)


from project.messages import register_messages

register_messages(app)


from project.search import register_search

register_search(app)
