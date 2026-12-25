import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import patch

import research_engine


class ResearchEngineTests(unittest.TestCase):
    def test_clean_text_removes_markup_and_collapses_whitespace(self):
        self.assertEqual(
            research_engine._clean_text("<b>Muscle</b>  building &amp; strength"),
            "Muscle building & strength",
        )

    def test_published_value_parses_rfc822_date(self):
        raw = format_datetime(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
        display, timestamp = research_engine._published_value(raw)
        self.assertEqual(display, "2026-12-20 12:00 UTC")
        self.assertIsNotNone(timestamp)

    def test_empty_topic_returns_validation_error(self):
        result = research_engine.research_web_sources("   ")
        self.assertEqual(result["results"], [])
        self.assertIn("Enter a research topic.", result["errors"])

    @patch("research_engine._fetch_feed")
    def test_sources_are_reported_independently(self, fetch):
        now = datetime.now(timezone.utc)
        stamp = now.timestamp()
        fetch.side_effect = [
            [{
                "title": "Recent India item",
                "url": "https://example.com/india",
                "summary": "",
                "published": "today",
                "source": "Google News RSS — India",
                "_sort_timestamp": stamp,
            }],
            RuntimeError("HTTP Error 429: Too Many Requests"),
        ]
        result = research_engine.research_web_sources(
            "fitness", region="India + Global", freshness_days=7
        )
        self.assertEqual(len(result["source_status"]), 3)
        self.assertEqual(result["source_status"][0]["status"], "success")
        self.assertEqual(result["source_status"][1]["status"], "error")
        self.assertEqual(result["source_status"][2]["status"], "error")
        self.assertEqual(len(result["results"]), 1)

    @patch("research_engine._fetch_feed")
    def test_ninety_day_reddit_window_uses_year_feed_then_filters_locally(self, fetch):
        fetch.return_value = []
        research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=90
        )
        reddit_url = fetch.call_args_list[-1].args[0]
        self.assertIn("t=year", reddit_url)

    @patch("research_engine.time.sleep")
    @patch("research_engine.urlopen")
    def test_http_429_retries_then_succeeds(self, urlopen_mock, sleep_mock):
        from urllib.error import HTTPError
        from io import BytesIO

        error = HTTPError(
            "https://example.com/feed", 429, "Too Many Requests",
            {"Retry-After": "0"}, BytesIO(b""),
        )
        good_xml = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><item>
        <title>Test item</title><link>https://example.com/item</link>
        <pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate>
        </item></channel></rss>"""
        response = BytesIO(good_xml)
        response.__enter__ = lambda self=response: self
        response.__exit__ = lambda *args: False
        urlopen_mock.side_effect = [error, response]
        items = research_engine._fetch_feed("https://example.com/feed", "Test")
        self.assertEqual(len(items), 1)
        self.assertEqual(urlopen_mock.call_count, 2)
        sleep_mock.assert_called_once()


    def test_relevance_score_and_label(self):
        score = research_engine.relevance_score("fitness bodybuilding", "Fitness bodybuilding training", "")
        self.assertGreaterEqual(score, 65)
        self.assertEqual(research_engine.relevance_label(score), "High")

    def test_empty_topic_scores_zero(self):
        self.assertEqual(research_engine.relevance_score(" ", "Any title"), 0)

    def test_reddit_is_community_discussion(self):
        result = research_engine.source_assessment("Reddit public RSS", "https://www.reddit.com/r/fitness")
        self.assertEqual(result["source_type"], "Community discussion")

    def test_duplicates_are_flagged_not_removed(self):
        items = [
            {"title": "Beginner Fitness Training Tips", "url": "https://a.test/1"},
            {"title": "Beginner Fitness Training Tips!", "url": "https://b.test/2"},
            {"title": "World news update", "url": "https://c.test/3"},
        ]
        result = research_engine.enrich_research_results(items, "fitness")
        self.assertEqual(len(result), 3)
        self.assertTrue(result[0]["possible_duplicate"])
        self.assertTrue(result[1]["possible_duplicate"])
        self.assertFalse(result[2]["possible_duplicate"])

if __name__ == "__main__":
    unittest.main()
