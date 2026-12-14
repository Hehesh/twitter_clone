import psycopg2

from flask import current_app, g
from psycopg2.extras import RealDictCursor


def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(
            current_app.config["DATABASE_URL"],
            cursor_factory=RealDictCursor,
            connect_timeout=5,
        )

    return g.db


def close_db(error=None):
    connection = g.pop("db", None)

    if connection is not None:
        connection.close()
