import secrets

from flask import (
    render_template,
    request,
    url_for,
)

from markupsafe import Markup, escape

from project.db import get_db
from project.spelling import suggest_query


PAGE_SIZE = 20
MAX_QUERY_LENGTH = 500


SEARCH_QUERY = """
    WITH ranked AS MATERIALIZED (
        SELECT
            t.id_tweets,
            t.id_users,
            t.created_at,
            t.text,
            t.search_vector <=> %s::tsquery AS distance
        FROM tweets AS t
        WHERE t.search_vector @@ %s::tsquery
        ORDER BY
            t.search_vector <=> %s::tsquery ASC,
            t.id_tweets DESC
        LIMIT %s
        OFFSET %s
    )
    SELECT
        r.id_tweets,
        r.id_users,
        r.created_at,
        r.text,
        r.distance,
        u.screen_name,
        u.name,
        ts_headline(
            'english',
            r.text,
            %s::tsquery,
            %s
        ) AS headline
    FROM ranked AS r
    JOIN users AS u USING (id_users)
    ORDER BY r.distance ASC, r.id_tweets DESC
"""


def safe_highlight(headline, start, stop):

    # Escape every character originating from the
    # database before introducing our own HTML tags.

    escaped = escape(headline)

    escaped = escaped.replace(
        start,
        Markup("<mark>"),
    )

    escaped = escaped.replace(
        stop,
        Markup("</mark>"),
    )

    return escaped


def search():

    query = request.args.get("q", "").strip()

    try:
        page = max(
            1,
            int(request.args.get("page", "1")),
        )
    except (ValueError, OverflowError):
        page = 1

    suggestion = None
    suggestion_url = None

    tweets = []
    error = None
    newer_url = None
    older_url = None

    if page > 1000000:
        page = 1

    if len(query) > MAX_QUERY_LENGTH:
        error = "Search query is too long."

    elif "\x00" in query:
        error = "Search contains an invalid character."

    elif query:

        with get_db().cursor() as cursor:

            cursor.execute("""
                SELECT
                    websearch_to_tsquery(
                        'english',
                        %s
                    )::TEXT AS parsed
            """, (query,))

            parsed = cursor.fetchone()["parsed"]

            if page == 1:
                suggestion = suggest_query(
                    cursor,
                    query,
                )

                if suggestion:
                    suggestion_url = url_for(
                        "search",
                        q=suggestion,
                        page=1,
                    )


            if parsed:

                token = secrets.token_hex(16)

                start = "HIGHLIGHTSTART" + token
                stop = "HIGHLIGHTSTOP" + token

                options = (
                    f"StartSel={start}, "
                    f"StopSel={stop}, "
                    "HighlightAll=true"
                )

                cursor.execute(
                    SEARCH_QUERY,
                    (
                        parsed,
                        parsed,
                        parsed,
                        PAGE_SIZE + 1,
                        (page - 1) * PAGE_SIZE,
                        parsed,
                        options,
                    ),
                )

                tweets = cursor.fetchall()

                has_next = len(tweets) > PAGE_SIZE
                tweets = tweets[:PAGE_SIZE]

                for tweet in tweets:

                    tweet["highlighted_text"] = (
                        safe_highlight(
                            tweet["headline"],
                            start,
                            stop,
                        )
                    )

                if page > 1:

                    newer_url = url_for(
                        "search",
                        q=query,
                        page=page - 1,
                    )

                if has_next:

                    older_url = url_for(
                        "search",
                        q=query,
                        page=page + 1,
                    )

    return render_template(
        "search.html",
        suggestion=suggestion,
        suggestion_url=suggestion_url,
        query=query,
        tweets=tweets,
        page=page,
        newer_url=newer_url,
        older_url=older_url,
        error=error,
    )


def register_search(app):

    app.add_url_rule(
        "/search",
        endpoint="search",
        view_func=search,
        methods=["GET"],
    )
