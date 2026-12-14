import re
import secrets

from flask import (
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from psycopg2 import errors

from werkzeug.security import (
    generate_password_hash,
    check_password_hash,
)

from project.db import get_db


USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{1,50}")


def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)

    return session["_csrf_token"]


def valid_csrf():
    expected = session.get("_csrf_token", "")
    supplied = request.form.get("_csrf_token", "")

    return bool(expected) and secrets.compare_digest(
        expected.encode("utf-8"),
        supplied.encode("utf-8"),
    )


def establish_session(user):
    session.clear()

    session["user_id"] = user["id_users"]
    session["screen_name"] = user["screen_name"]


def login():

    if session.get("user_id") is not None:
        return redirect(url_for("home"))

    error = None
    username = ""

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        if not valid_csrf():
            error = "Invalid form token. Please try again."

        elif not username or not password:
            error = "Enter both username and password."

        elif len(username) > 50 or len(password) > 256:
            error = "Incorrect username or password."

        else:
            with get_db().cursor() as cursor:

                cursor.execute("""
                    SELECT
                        u.id_users,
                        u.screen_name,
                        c.password_hash
                    FROM users AS u
                    JOIN credentials AS c
                        USING (id_users)
                    WHERE lower(u.screen_name) = lower(%s)
                """, (username,))

                user = cursor.fetchone()

            if user is None or not check_password_hash(
                user["password_hash"],
                password,
            ):
                error = "Incorrect username or password."

            else:
                establish_session(user)

                return redirect(url_for("home"))

    return render_template(
        "login.html",
        username=username,
        error=error,
    )


def create_account():

    if session.get("user_id") is not None:
        return redirect(url_for("home"))

    error = None
    username = ""

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        confirmation = request.form.get(
            "confirm_password", ""
        )

        if not valid_csrf():
            error = "Invalid form token. Please try again."

        elif not USERNAME_PATTERN.fullmatch(username):
            error = (
                "Username must contain 1-50 letters, "
                "numbers or underscores."
            )

        elif password != confirmation:
            error = "Passwords do not match."

        elif not password:
            error = "Password cannot be empty."

        elif len(password) > 256:
            error = "Password is too long."

        else:

            password_hash = generate_password_hash(
                password,
                method="scrypt",
            )

            connection = get_db()

            try:
                with connection.cursor() as cursor:

                    cursor.execute("""
                        INSERT INTO users (
                            screen_name,
                            name
                        )
                        VALUES (%s, %s)
                        RETURNING id_users, screen_name
                    """, (username, username))

                    user = cursor.fetchone()

                    cursor.execute("""
                        INSERT INTO credentials (
                            id_users,
                            password_hash
                        )
                        VALUES (%s, %s)
                    """, (
                        user["id_users"],
                        password_hash,
                    ))

                connection.commit()

            except errors.UniqueViolation:

                connection.rollback()

                error = "Username already exists."

            else:

                establish_session(user)

                return redirect(url_for("home"))

    return render_template(
        "create_account.html",
        username=username,
        error=error,
    )


def logout():

    if session.get("user_id") is None:
        return redirect(url_for("home"))

    if request.method == "POST":

        if not valid_csrf():
            return render_template(
                "logout.html",
                error="Invalid form token. Please try again.",
            )

        session.clear()

        return redirect(url_for("home"))

    return render_template(
        "logout.html",
        error=None,
    )


def register_auth(app):

    app.add_url_rule(
        "/login",
        endpoint="login",
        view_func=login,
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/create_account",
        endpoint="create_account",
        view_func=create_account,
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/logout",
        endpoint="logout",
        view_func=logout,
        methods=["GET", "POST"],
    )

    app.jinja_env.globals["csrf_token"] = csrf_token
