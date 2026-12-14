#!/usr/bin/env python3

import sys
import unittest
import uuid

from html.parser import HTMLParser
from http.cookiejar import CookieJar

from urllib.parse import urlencode, urljoin
from urllib.request import (
    build_opener,
    HTTPCookieProcessor,
)


BASE_URL = (
    sys.argv.pop(1)
    if len(sys.argv) > 1
    else "http://127.0.0.1:1131/"
)

PASSWORD = "test-password-123"


class PageParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.links = set()
        self.inputs = {}

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "a" and "href" in attrs:
            self.links.add(attrs["href"])

        if tag == "input" and "name" in attrs:
            self.inputs[attrs["name"]] = attrs


class Browser:

    def __init__(self):

        self.cookies = CookieJar()

        self.opener = build_opener(
            HTTPCookieProcessor(self.cookies)
        )

    def request(self, route, data=None):

        url = urljoin(BASE_URL, route)

        payload = (
            urlencode(data).encode()
            if data is not None
            else None
        )

        with self.opener.open(
            url,
            data=payload,
            timeout=15,
        ) as response:

            status = response.status
            final_url = response.geturl()
            content = response.read().decode("utf-8")

        page = PageParser()
        page.feed(content)

        return status, final_url, content, page

    def get(self, route):
        return self.request(route)

    def post(self, route, data, csrf=True):

        fields = dict(data)

        if csrf:
            _, _, _, page = self.get(route)

            fields["_csrf_token"] = (
                page.inputs["_csrf_token"]["value"]
            )

        return self.request(route, fields)

    def register(self, username, password=PASSWORD):

        return self.post(
            "/create_account",
            {
                "username": username,
                "password": password,
                "confirm_password": password,
            },
        )

    def login(self, username, password=PASSWORD):

        return self.post(
            "/login",
            {
                "username": username,
                "password": password,
            },
        )

    def logout(self):

        return self.post("/logout", {})


class AuthenticationTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.username = "ci_" + uuid.uuid4().hex

        browser = Browser()

        status, url, _, page = browser.register(
            cls.username
        )

        if status != 200 or url != BASE_URL:
            raise AssertionError(
                f"Account setup failed: {status}, {url}"
            )

        if "/logout" not in page.links:
            raise AssertionError(
                "Registration did not establish session"
            )

    def test_anonymous_navigation(self):

        browser = Browser()

        _, _, _, page = browser.get("/")

        self.assertIn("/", page.links)
        self.assertIn("/login", page.links)
        self.assertIn("/create_account", page.links)

        self.assertNotIn("/logout", page.links)
        self.assertNotIn("/create_message", page.links)

    def test_password_fields(self):

        browser = Browser()

        _, _, _, page = browser.get("/login")

        self.assertEqual(
            page.inputs["password"]["type"],
            "password",
        )

        _, _, _, page = browser.get("/create_account")

        for field in ("password", "confirm_password"):

            self.assertEqual(
                page.inputs[field]["type"],
                "password",
            )

    def test_successful_login(self):

        browser = Browser()

        status, url, _, page = browser.login(
            self.username
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)
        self.assertIn("/logout", page.links)

        self.assertNotIn("/login", page.links)
        self.assertNotIn("/create_account", page.links)

    def test_case_insensitive_login(self):

        browser = Browser()

        _, url, _, page = browser.login(
            self.username.upper()
        )

        self.assertEqual(url, BASE_URL)
        self.assertIn("/logout", page.links)

    def test_incorrect_password(self):

        browser = Browser()

        _, _, content, page = browser.login(
            self.username,
            "wrong-password",
        )

        self.assertIn(
            "Incorrect username or password.",
            content,
        )

        self.assertNotIn("/logout", page.links)

    def test_unknown_user(self):

        browser = Browser()

        _, _, content, page = browser.login(
            "missing_" + uuid.uuid4().hex
        )

        self.assertIn(
            "Incorrect username or password.",
            content,
        )

        self.assertNotIn("/logout", page.links)

    def test_duplicate_account(self):

        browser = Browser()

        _, _, content, _ = browser.register(
            self.username.upper()
        )

        self.assertIn(
            "Username already exists.",
            content,
        )

    def test_password_mismatch(self):

        browser = Browser()

        _, _, content, page = browser.post(
            "/create_account",
            {
                "username": "ci_" + uuid.uuid4().hex,
                "password": PASSWORD,
                "confirm_password": "different",
            },
        )

        self.assertIn(
            "Passwords do not match.",
            content,
        )

        self.assertNotIn("/logout", page.links)

    def test_successful_registration(self):

        browser = Browser()

        username = "ci_" + uuid.uuid4().hex

        status, url, _, page = browser.register(
            username
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)
        self.assertIn("/logout", page.links)

        browser.logout()

        _, url, _, page = browser.login(username)

        self.assertEqual(url, BASE_URL)
        self.assertIn("/logout", page.links)

    def test_logout(self):

        browser = Browser()

        browser.login(self.username)

        self.assertTrue(
            any(
                cookie.name == "session"
                for cookie in browser.cookies
            )
        )

        status, url, _, page = browser.logout()

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)

        self.assertNotIn("/logout", page.links)
        self.assertIn("/login", page.links)
        self.assertIn("/create_account", page.links)

        self.assertFalse(
            any(
                cookie.name == "session"
                for cookie in browser.cookies
            )
        )

    def test_anonymous_logout(self):

        browser = Browser()

        status, url, _, _ = browser.get("/logout")

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)

    def test_imported_user_cannot_login(self):

        browser = Browser()

        _, _, content, page = browser.login(
            "demo_user_1"
        )

        self.assertIn(
            "Incorrect username or password.",
            content,
        )

        self.assertNotIn("/logout", page.links)

    def test_sql_injection_login(self):

        browser = Browser()

        _, _, content, page = browser.login(
            "' OR 1=1 --",
            "anything",
        )

        self.assertIn(
            "Incorrect username or password.",
            content,
        )

        self.assertNotIn("/logout", page.links)

    def test_missing_csrf_token(self):

        browser = Browser()

        _, _, content, page = browser.post(
            "/login",
            {
                "username": self.username,
                "password": PASSWORD,
            },
            csrf=False,
        )

        self.assertIn("Invalid form token", content)
        self.assertNotIn("/logout", page.links)

    def test_logout_requires_csrf(self):

        browser = Browser()

        browser.login(self.username)

        _, _, content, page = browser.post(
            "/logout",
            {},
            csrf=False,
        )

        self.assertIn("Invalid form token", content)
        self.assertIn("/logout", page.links)


if __name__ == "__main__":
    unittest.main(verbosity=2)
