#!/usr/bin/env python3

import unittest
import uuid

from html.parser import HTMLParser
from urllib.parse import urlencode

from test_auth import Browser


class SearchPage(HTMLParser):

    def __init__(self):
        super().__init__()
        self.ids = []
        self.distances = []
        self.links = {}
        self.marks = 0
        self.scripts = 0

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "article" and "data-tweet-id" in attrs:

            self.ids.append(
                int(attrs["data-tweet-id"])
            )

            if "data-distance" in attrs:

                self.distances.append(
                    float(attrs["data-distance"])
                )

        if tag == "a" and "rel" in attrs:

            self.links[attrs["rel"]] = attrs.get(
                "href"
            )

        if tag == "mark":
            self.marks += 1

        if tag == "script":
            self.scripts += 1


def fetch_search(browser, query, page=1):

    path = "/search?" + urlencode({
        "q": query,
        "page": page,
    })

    return fetch_path(browser, path)


def fetch_path(browser, path):

    status, _, content, _ = browser.get(path)

    if status != 200:
        raise AssertionError(
            f"Unexpected status: {status}"
        )

    parsed = SearchPage()
    parsed.feed(content)

    return content, parsed


class SearchTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.username = "search_" + uuid.uuid4().hex

        browser = Browser()

        _, _, _, page = browser.register(
            cls.username
        )

        if "/logout" not in page.links:
            raise AssertionError(
                "Account setup failed"
            )

    def authenticated_browser(self):

        browser = Browser()

        _, _, _, page = browser.login(
            self.username
        )

        self.assertIn("/logout", page.links)

        return browser

    def test_anonymous_navigation(self):

        browser = Browser()

        _, _, _, page = browser.get("/")

        self.assertIn("/search", page.links)

    def test_authenticated_navigation(self):

        browser = self.authenticated_browser()

        _, _, _, page = browser.get("/")

        self.assertIn("/search", page.links)

    def test_empty_search_form(self):

        browser = Browser()

        _, _, _, page = browser.get("/search")

        self.assertIn("q", page.inputs)

    def test_search_matches(self):

        browser = Browser()

        content, page = fetch_search(
            browser,
            "database",
        )

        self.assertEqual(len(page.ids), 20)

        self.assertTrue(
            "database" in content.lower()
        )

    def test_relevance_order(self):

        browser = Browser()

        _, page = fetch_search(
            browser,
            "database",
        )

        self.assertEqual(
            len(page.distances),
            len(page.ids),
        )

        self.assertEqual(
            page.distances,
            sorted(page.distances),
        )

    def test_highlighted_results(self):

        browser = Browser()

        _, page = fetch_search(
            browser,
            "database",
        )

        self.assertGreaterEqual(
            page.marks,
            len(page.ids),
        )

    def test_search_pagination(self):

        browser = Browser()

        _, first = fetch_search(
            browser,
            "database",
        )

        self.assertIn("next", first.links)
        self.assertNotIn("prev", first.links)

        _, second = fetch_path(
            browser,
            first.links["next"],
        )

        self.assertEqual(len(second.ids), 20)

        self.assertFalse(
            set(first.ids) & set(second.ids)
        )

        self.assertLessEqual(
            first.distances[-1],
            second.distances[0],
        )

        self.assertIn("prev", second.links)

        _, back = fetch_path(
            browser,
            second.links["prev"],
        )

        self.assertEqual(first.ids, back.ids)

    def test_no_matches(self):

        browser = Browser()

        content, page = fetch_search(
            browser,
            "nonexistent" + uuid.uuid4().hex,
        )

        self.assertEqual(len(page.ids), 0)

        self.assertIn(
            "No matching messages found.",
            content,
        )

    def test_stopwords(self):

        browser = Browser()

        _, page = fetch_search(
            browser,
            "the and a",
        )

        self.assertEqual(len(page.ids), 0)

    def test_phrase_search(self):

        browser = Browser()

        _, page = fetch_search(
            browser,
            '"financial markets"',
        )

        self.assertGreater(len(page.ids), 0)

        self.assertGreater(page.marks, 0)

    def test_invalid_page_parameter(self):

        browser = Browser()

        _, page = fetch_search(
            browser,
            "database",
            page="invalid",
        )

        self.assertEqual(len(page.ids), 20)

    def test_sql_special_characters(self):

        browser = Browser()

        fetch_search(
            browser,
            "'; DROP TABLE tweets; --",
        )

        _, _, health, _ = browser.get("/health")

        self.assertIn('"ok"', health)

        _, page = fetch_search(
            browser,
            "database",
        )

        self.assertEqual(len(page.ids), 20)

    def test_new_message_searchable(self):

        browser = self.authenticated_browser()

        token = "searchtoken" + uuid.uuid4().hex

        browser.post(
            "/create_message",
            {"text": "New indexed message " + token},
        )

        content, page = fetch_search(
            browser,
            token,
        )

        self.assertEqual(len(page.ids), 1)

        self.assertIn(token, content)

        self.assertGreaterEqual(page.marks, 1)

    def test_highlight_html_safety(self):

        browser = self.authenticated_browser()

        token = "highlight" + uuid.uuid4().hex

        message = (
            token
            + " <script>alert('unsafe')</script>"
            + " <img src=x onerror=alert(1)>"
        )

        browser.post(
            "/create_message",
            {"text": message},
        )

        content, page = fetch_search(
            browser,
            token,
        )

        self.assertEqual(len(page.ids), 1)

        self.assertEqual(page.scripts, 0)

        self.assertNotIn(
            "<img src=x",
            content,
        )

        self.assertGreaterEqual(page.marks, 1)

    def test_oversized_query(self):

        browser = Browser()

        content, _ = fetch_search(
            browser,
            "a" * 501,
        )

        self.assertIn(
            "Search query is too long.",
            content,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
