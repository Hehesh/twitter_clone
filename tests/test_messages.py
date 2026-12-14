#!/usr/bin/env python3

import unittest
import uuid

from datetime import datetime, timezone
from html.parser import HTMLParser

from test_auth import BASE_URL, Browser


class TimelineParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.ids = []
        self.timestamps = []

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "article" and "data-tweet-id" in attrs:
            self.ids.append(int(attrs["data-tweet-id"]))

        if tag == "time" and "datetime" in attrs:
            self.timestamps.append(
                datetime.fromisoformat(attrs["datetime"])
            )


class MessageTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.username = "msg_" + uuid.uuid4().hex

        browser = Browser()

        status, url, _, page = browser.register(
            cls.username
        )

        if status != 200 or url != BASE_URL:
            raise AssertionError("Account setup failed")

        if "/logout" not in page.links:
            raise AssertionError("Registration failed")

    def authenticated_browser(self):

        browser = Browser()

        status, url, _, page = browser.login(
            self.username
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)
        self.assertIn("/logout", page.links)

        return browser

    def test_anonymous_navigation(self):

        browser = Browser()

        _, _, _, page = browser.get("/")

        self.assertNotIn(
            "/create_message",
            page.links,
        )

    def test_authenticated_navigation(self):

        browser = self.authenticated_browser()

        _, _, _, page = browser.get("/")

        self.assertIn(
            "/create_message",
            page.links,
        )

    def test_anonymous_get(self):

        browser = Browser()

        status, url, _, _ = browser.get(
            "/create_message"
        )

        self.assertEqual(status, 200)
        self.assertTrue(url.endswith("/login"))

    def test_anonymous_post(self):

        browser = Browser()

        message = "Unauthorized " + uuid.uuid4().hex

        _, url, _, _ = browser.request(
            "/create_message",
            {"text": message},
        )

        self.assertTrue(url.endswith("/login"))

        _, _, content, _ = browser.get("/")

        self.assertNotIn(message, content)

    def test_message_form(self):

        browser = self.authenticated_browser()

        status, _, content, page = browser.get(
            "/create_message"
        )

        self.assertEqual(status, 200)
        self.assertIn('name="text"', content)
        self.assertIn("_csrf_token", page.inputs)

    def test_successful_message(self):

        browser = self.authenticated_browser()

        message = (
            "PostgreSQL message test "
            + uuid.uuid4().hex
        )

        started = datetime.now(timezone.utc)

        status, url, content, _ = browser.post(
            "/create_message",
            {"text": message},
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)

        self.assertIn(message, content)
        self.assertIn("@" + self.username, content)

        timeline = TimelineParser()
        timeline.feed(content)

        self.assertEqual(len(timeline.ids), 20)

        self.assertLess(timeline.ids[0], 0)

        self.assertGreaterEqual(
            timeline.timestamps[0],
            started,
        )

        self.assertIn(
            message,
            content.split('class="tweet-body"', 1)[1]
                   .split("</p>", 1)[0],
        )

    def test_empty_message(self):

        browser = self.authenticated_browser()

        _, _, content, _ = browser.post(
            "/create_message",
            {"text": "   "},
        )

        self.assertIn(
            "Message cannot be empty.",
            content,
        )

    def test_invalid_character(self):

        browser = self.authenticated_browser()

        _, _, content, _ = browser.post(
            "/create_message",
            {"text": "Invalid\x00message"},
        )

        self.assertIn(
            "Message contains an invalid character.",
            content,
        )

    def test_missing_csrf_token(self):

        browser = self.authenticated_browser()

        message = "CSRF rejected " + uuid.uuid4().hex

        _, _, content, _ = browser.post(
            "/create_message",
            {"text": message},
            csrf=False,
        )

        self.assertIn("Invalid form token", content)

        _, _, content, _ = browser.get("/")

        self.assertNotIn(message, content)

    def test_html_escaping(self):

        browser = self.authenticated_browser()

        payload = (
            "<script>alert('"
            + uuid.uuid4().hex
            + "')</script>"
        )

        _, _, content, _ = browser.post(
            "/create_message",
            {"text": payload},
        )

        self.assertNotIn(payload, content)
        self.assertIn("&lt;script&gt;", content)
        self.assertIn("&lt;/script&gt;", content)

    def test_sql_special_characters(self):

        browser = self.authenticated_browser()

        message = (
            "'; DROP TABLE tweets; -- "
            + uuid.uuid4().hex
        )

        status, url, content, _ = browser.post(
            "/create_message",
            {"text": message},
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)

        self.assertIn(
            "DROP TABLE tweets;",
            content,
        )

        _, _, health, _ = browser.get("/health")

        self.assertIn('"status"', health)
        self.assertIn('"ok"', health)

    def test_multiline_unicode_message(self):

        browser = self.authenticated_browser()

        message = (
            "First line\n"
            "Second line — café 日本語"
        )

        status, url, content, _ = browser.post(
            "/create_message",
            {"text": message},
        )

        self.assertEqual(status, 200)
        self.assertEqual(url, BASE_URL)
        self.assertIn(message, content)

    def test_logout_prevents_posting(self):

        browser = self.authenticated_browser()

        browser.logout()

        _, url, _, _ = browser.get(
            "/create_message"
        )

        self.assertTrue(url.endswith("/login"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
