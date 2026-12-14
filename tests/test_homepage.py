#!/usr/bin/env python3

import sys
import unittest

from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlencode
from urllib.request import urlopen


BASE_URL = (
    sys.argv.pop(1)
    if len(sys.argv) > 1
    else "http://127.0.0.1:1131/"
)


class PageParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.ids = []
        self.timestamps = []
        self.links = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "article" and "data-tweet-id" in attrs:
            self.ids.append(int(attrs["data-tweet-id"]))

        if tag == "time" and "datetime" in attrs:
            self.timestamps.append(
                datetime.fromisoformat(attrs["datetime"])
            )

        if tag == "a" and "rel" in attrs:
            self.links[attrs["rel"]] = attrs.get("href")


def fetch_page(path=""):
    url = urljoin(BASE_URL, path)

    with urlopen(url, timeout=10) as response:

        if response.status != 200:
            raise AssertionError(
                f"Unexpected HTTP status: {response.status}"
            )

        content = response.read().decode("utf-8")

    parser = PageParser()
    parser.feed(content)

    return parser


class HomepageTests(unittest.TestCase):

    def test_homepage_count(self):
        page = fetch_page()

        self.assertEqual(len(page.ids), 20)
        self.assertEqual(len(page.timestamps), 20)
        self.assertEqual(len(set(page.ids)), 20)

    def test_chronological_order(self):
        page = fetch_page()

        ordering = list(zip(page.timestamps, page.ids))

        self.assertEqual(
            ordering,
            sorted(ordering, reverse=True),
        )

    def test_first_page_navigation(self):
        page = fetch_page()

        self.assertIn("next", page.links)
        self.assertNotIn("prev", page.links)

    def test_older_page(self):
        first = fetch_page()
        second = fetch_page(first.links["next"])

        self.assertEqual(len(second.ids), 20)

        self.assertFalse(
            set(first.ids) & set(second.ids)
        )

        self.assertGreater(
            (first.timestamps[-1], first.ids[-1]),
            (second.timestamps[0], second.ids[0]),
        )

        self.assertIn("prev", second.links)

    def test_bidirectional_pagination(self):
        first = fetch_page()
        second = fetch_page(first.links["next"])
        third = fetch_page(second.links["next"])

        back_to_second = fetch_page(third.links["prev"])
        back_to_first = fetch_page(
            back_to_second.links["prev"]
        )

        self.assertEqual(second.ids, back_to_second.ids)
        self.assertEqual(first.ids, back_to_first.ids)

    def test_malformed_pagination(self):
        query = urlencode({
            "direction": "older",
            "timestamp": "not-a-date",
            "id": "not-an-id",
        })

        page = fetch_page("?" + query)

        self.assertEqual(len(page.ids), 20)

    def test_sql_injection_input(self):
        query = urlencode({
            "direction": "older",
            "timestamp": "2020-01-01T00:00:00+00:00",
            "id": "1; DROP TABLE tweets; --",
        })

        page = fetch_page("?" + query)

        self.assertEqual(len(page.ids), 20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
