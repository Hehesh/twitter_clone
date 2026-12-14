from datetime import datetime

from flask import request, url_for

from project.db import get_db


PAGE_SIZE = 20

BASE_QUERY = """
    SELECT
        t.id_tweets,
        t.id_users,
        t.text,
        t.created_at,
        u.screen_name,
        u.name
    FROM tweets AS t
    JOIN users AS u USING (id_users)
"""

FIRST_PAGE_QUERY = BASE_QUERY + """
    ORDER BY t.created_at DESC, t.id_tweets DESC
    LIMIT %s
"""

OLDER_PAGE_QUERY = BASE_QUERY + """
    WHERE (t.created_at, t.id_tweets) < (%s, %s)
    ORDER BY t.created_at DESC, t.id_tweets DESC
    LIMIT %s
"""

NEWER_PAGE_QUERY = BASE_QUERY + """
    WHERE (t.created_at, t.id_tweets) > (%s, %s)
    ORDER BY t.created_at ASC, t.id_tweets ASC
    LIMIT %s
"""

CHECK_NEWER_QUERY = """
    SELECT EXISTS (
        SELECT 1
        FROM tweets
        WHERE (created_at, id_tweets) > (%s, %s)
    ) AS available
"""

CHECK_OLDER_QUERY = """
    SELECT EXISTS (
        SELECT 1
        FROM tweets
        WHERE (created_at, id_tweets) < (%s, %s)
    ) AS available
"""


def parse_cursor():
    direction = request.args.get("direction")

    if direction is None:
        return None

    if direction not in ("older", "newer"):
        raise ValueError("Invalid pagination direction")

    timestamp = datetime.fromisoformat(
        request.args.get("timestamp", "")
    )

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp must contain timezone")

    tweet_id = int(request.args.get("id", ""))

    if not -(2**63) <= tweet_id < 2**63:
        raise ValueError("Invalid tweet ID")

    return direction, timestamp, tweet_id


def page_url(direction, tweet):
    return url_for(
        "home",
        direction=direction,
        timestamp=tweet["created_at"].isoformat(),
        id=tweet["id_tweets"],
    )


def get_feed():
    pagination = parse_cursor()

    with get_db().cursor() as cursor:

        if pagination is None:
            cursor.execute(
                FIRST_PAGE_QUERY,
                (PAGE_SIZE + 1,),
            )
            direction = "older"

        else:
            direction, timestamp, tweet_id = pagination

            query = (
                OLDER_PAGE_QUERY
                if direction == "older"
                else NEWER_PAGE_QUERY
            )

            cursor.execute(
                query,
                (timestamp, tweet_id, PAGE_SIZE + 1),
            )

        tweets = cursor.fetchall()

        extra_record = len(tweets) > PAGE_SIZE
        tweets = tweets[:PAGE_SIZE]

        # Newer pages are retrieved in ascending order
        # to obtain the closest records to the cursor.
        # Reverse them before displaying the timeline.

        if direction == "newer":
            tweets.reverse()

        newer_url = None
        older_url = None

        if tweets:

            first = tweets[0]
            last = tweets[-1]

            if direction == "older":

                has_older = extra_record

                cursor.execute(
                    CHECK_NEWER_QUERY,
                    (
                        first["created_at"],
                        first["id_tweets"],
                    ),
                )

                has_newer = cursor.fetchone()["available"]

            else:

                has_newer = extra_record

                cursor.execute(
                    CHECK_OLDER_QUERY,
                    (
                        last["created_at"],
                        last["id_tweets"],
                    ),
                )

                has_older = cursor.fetchone()["available"]

            if has_newer:
                newer_url = page_url("newer", first)

            if has_older:
                older_url = page_url("older", last)

    return tweets, newer_url, older_url
