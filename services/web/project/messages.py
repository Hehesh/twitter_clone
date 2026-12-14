from flask import (
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from psycopg2 import errors

from project.auth import valid_csrf
from project.db import get_db


def create_message():

    user_id = session.get("user_id")

    if user_id is None:
        return redirect(url_for("login"))

    error = None
    message = ""

    if request.method == "POST":

        message = request.form.get("text", "")

        if not valid_csrf():
            error = "Invalid form token. Please try again."

        elif not message.strip():
            error = "Message cannot be empty."

        elif "\x00" in message:
            error = "Message contains an invalid character."

        else:

            connection = get_db()

            try:
                with connection.cursor() as cursor:

                    cursor.execute("""
                        INSERT INTO tweets (
                            id_users,
                            text
                        )
                        VALUES (%s, %s)
                    """, (
                        user_id,
                        message,
                    ))

                connection.commit()

            except errors.ForeignKeyViolation:

                connection.rollback()
                session.clear()

                return redirect(url_for("login"))

            return redirect(url_for("home"))

    return render_template(
        "create_message.html",
        message=message,
        error=error,
    )


def register_messages(app):

    app.add_url_rule(
        "/create_message",
        endpoint="create_message",
        view_func=create_message,
        methods=["GET", "POST"],
    )
