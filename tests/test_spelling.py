#!/usr/bin/env python3

import unittest

from html.parser import HTMLParser
from urllib.parse import urlencode, urlparse, parse_qs

from test_auth import Browser
from test_search import SearchPage


class SuggestionParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.suggestion_url = None

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if (
            tag == "a"
            and attrs.get("id") == "spelling-suggestion-link"
        ):
            self.suggestion_url = attrs.get("href")


def search(browser, query, page=1):

    path = "/search?" + urlencode({
        "q": query,
        "page": page,
    })

    status, _, content, _ = browser.get(path)

    if status != 200:
        raise AssertionError(
            f"Unexpected HTTP status: {status}"
        )

    suggestion = SuggestionParser()
    suggestion.feed(content)

    results = SearchPage()
    results.feed(content)

    return suggestion, results, content


def corrected_query(suggestion):

    if not suggestion.suggestion_url:
        return None

    parameters = parse_qs(
        urlparse(suggestion.suggestion_url).query
    )

    return parameters.get("q", [None])[0]


class SpellingTests(unittest.TestCase):

    def test_database_typo(self):

        suggestion, _, _ = search(
            Browser(),
            "databse",
        )

        self.assertEqual(
            corrected_query(suggestion),
            "database",
        )

    def test_forecasting_typo(self):

        suggestion, _, _ = search(
            Browser(),
            "forcasting",
        )

        self.assertEqual(
            corrected_query(suggestion),
            "forecasting",
        )

    def test_multiple_words(self):

        suggestion, _, _ = search(
            Browser(),
            "financial marktes",
        )

        self.assertEqual(
            corrected_query(suggestion),
            "financial markets",
        )

    def test_preserves_correct_words(self):

        suggestion, _, _ = search(
            Browser(),
            "databse indexing",
        )

        self.assertEqual(
            corrected_query(suggestion),
            "database indexing",
        )

    def test_preserves_phrase(self):

        suggestion, _, _ = search(
            Browser(),
            '"financial marktes"',
        )

        self.assertEqual(
            corrected_query(suggestion),
            '"financial markets"',
        )

    def test_correct_spelling(self):

        suggestion, results, _ = search(
            Browser(),
            "database",
        )

        self.assertIsNone(
            suggestion.suggestion_url
        )

        self.assertGreater(len(results.ids), 0)

    def test_unrecognizable_word(self):

        suggestion, _, _ = search(
            Browser(),
            "zzzzqqqqxxxx",
        )

        self.assertIsNone(
            suggestion.suggestion_url
        )

    def test_empty_query(self):

        suggestion, _, _ = search(
            Browser(),
            "",
        )

        self.assertIsNone(
            suggestion.suggestion_url
        )

    def test_stopwords(self):

        suggestion, _, _ = search(
            Browser(),
            "the and a",
        )

        self.assertIsNone(
            suggestion.suggestion_url
        )

    def test_suggestion_link_works(self):

        browser = Browser()

        suggestion, _, _ = search(
            browser,
            "databse",
        )

        self.assertIsNotNone(
            suggestion.suggestion_url
        )

        status, _, content, _ = browser.get(
            suggestion.suggestion_url
        )

        self.assertEqual(status, 200)

        results = SearchPage()
        results.feed(content)

        self.assertGreater(len(results.ids), 0)
        self.assertGreater(results.marks, 0)

    def test_preserves_original_query(self):

        _, _, content = search(
            Browser(),
            "databse",
        )

        self.assertIn(
            'value="databse"',
            content,
        )

    def test_sql_special_characters(self):

        browser = Browser()

        search(
            browser,
            "'; DROP TABLE search_words; --",
        )

        suggestion, _, _ = search(
            browser,
            "databse",
        )

        self.assertEqual(
            corrected_query(suggestion),
            "database",
        )

    def test_second_page(self):

        suggestion, _, _ = search(
            Browser(),
            "databse",
            page=2,
        )

        self.assertIsNone(
            suggestion.suggestion_url
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
