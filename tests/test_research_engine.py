import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

import research_engine


class ResearchEngineTests(unittest.TestCase):
    @staticmethod
    def item(title, url, timestamp=None, source="Google News RSS — India"):
        timestamp = timestamp or datetime.now(timezone.utc).timestamp()
        return {
            "title": title,
            "url": url,
            "summary": "Fitness training research",
            "published": "recent",
            "source": source,
            "_sort_timestamp": timestamp,
        }

    @staticmethod
    def response(payload):
        response = BytesIO(payload)
        response.__enter__ = lambda self=response: self
        response.__exit__ = lambda *args: False
        return response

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

    def test_published_value_converts_timezone_to_utc(self):
        display, timestamp = research_engine._published_value(
            "2026-01-02T03:04:05+05:30"
        )
        self.assertEqual(display, "2026-01-01 21:34 UTC")
        self.assertEqual(
            datetime.fromtimestamp(timestamp, timezone.utc),
            datetime(2026, 1, 1, 21, 34, 5, tzinfo=timezone.utc),
        )

    def test_empty_topic_returns_validation_error(self):
        result = research_engine.research_web_sources("   ")
        self.assertEqual(result["results"], [])
        self.assertIn("Enter a research topic.", result["errors"])

    @patch("research_engine._fetch_feed")
    def test_sources_are_reported_independently(self, fetch):
        now = datetime.now(timezone.utc)
        stamp = now.timestamp()
        item = {
                "title": "Recent India item",
                "url": "https://example.com/india",
                "summary": "",
                "published": "today",
                "source": "Google News RSS — India",
                "_sort_timestamp": stamp,
            }

        def fetch_source(url, source_name, limit=12):
            if "ceid=IN:en" in url:
                return [item]
            raise RuntimeError("HTTP Error 429: Too Many Requests")

        fetch.side_effect = fetch_source
        result = research_engine.research_web_sources(
            "fitness", region="India + Global", freshness_days=7
        )
        self.assertEqual(len(result["source_status"]), 3)
        self.assertEqual(result["source_status"][0]["status"], "success")
        self.assertEqual(result["source_status"][1]["status"], "error")
        self.assertEqual(result["source_status"][2]["status"], "error")
        self.assertEqual(len(result["results"]), 1)

    @patch("research_engine._fetch_feed")
    def test_reddit_results_survive_google_news_failure(self, fetch):
        reddit_item = self.item(
            "Fitness training guide", "https://reddit.com/r/fitness/1",
            source="Reddit public RSS",
        )

        def fetch_source(url, source_name, limit=12):
            if "news.google.com" in url:
                raise HTTPError(url, 404, "Not Found", {}, BytesIO())
            return [reddit_item]

        fetch.side_effect = fetch_source
        result = research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=7
        )
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["source"], "Reddit public RSS")
        self.assertEqual(result["source_status"][0]["status"], "error")
        self.assertEqual(result["source_status"][1]["status"], "success")

    @patch("research_engine._fetch_feed")
    def test_all_sources_failing_is_an_error_not_empty_success(self, fetch):
        fetch.side_effect = HTTPError(
            "https://example.com/feed", 404, "Not Found", {}, BytesIO()
        )
        result = research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=7
        )
        self.assertEqual(result["research_status"], "error")
        self.assertFalse(result["results"])
        self.assertEqual(len(result["errors"]), 2)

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
        error = HTTPError(
            "https://example.com/feed", 429, "Too Many Requests",
            {"Retry-After": "0"}, BytesIO(b""),
        )
        good_xml = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><item>
        <title>Test item</title><link>https://example.com/item</link>
        <pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate>
        </item></channel></rss>"""
        urlopen_mock.side_effect = [error, self.response(good_xml)]
        items = research_engine._fetch_feed("https://example.com/feed", "Test")
        self.assertEqual(len(items), 1)
        self.assertEqual(urlopen_mock.call_count, 2)
        sleep_mock.assert_called_once()

    @patch("research_engine.time.sleep")
    @patch("research_engine.urlopen")
    def test_http_404_is_not_retried_by_fetcher(self, urlopen_mock, sleep_mock):
        urlopen_mock.side_effect = HTTPError(
            "https://example.com/feed", 404, "Not Found", {}, BytesIO()
        )
        with self.assertRaises(HTTPError):
            research_engine._fetch_feed("https://example.com/feed", "Test")
        self.assertEqual(urlopen_mock.call_count, 1)
        sleep_mock.assert_not_called()

    @patch("research_engine.urlopen")
    def test_malformed_rss_is_reported_as_parse_failure(self, urlopen_mock):
        urlopen_mock.return_value = self.response(b"<rss><channel><item>")
        with self.assertRaises(research_engine.ET.ParseError):
            research_engine._fetch_feed("https://example.com/feed", "Test")

    @patch("research_engine.urlopen")
    def test_non_feed_xml_is_not_reported_as_an_empty_feed(self, urlopen_mock):
        urlopen_mock.return_value = self.response(b"<html><body>Blocked</body></html>")
        with self.assertRaisesRegex(research_engine.ET.ParseError, "Unsupported RSS"):
            research_engine._fetch_feed("https://example.com/feed", "Test")

    @patch("research_engine.urlopen")
    def test_missing_publication_date_is_kept_as_unverifiable(self, urlopen_mock):
        xml = b"""<rss><channel><item>
        <title>Undated fitness article</title>
        <link>https://example.com/undated</link>
        </item></channel></rss>"""
        urlopen_mock.return_value = self.response(xml)
        items = research_engine._fetch_feed("https://example.com/feed", "Test")
        self.assertEqual(items[0]["published"], "Date not supplied")
        self.assertIsNone(items[0]["_sort_timestamp"])

    @patch("research_engine._fetch_feed")
    def test_15_google_items_survive_complete_research_pipeline(self, fetch):
        now = datetime.now(timezone.utc).timestamp()
        items = [
            self.item(
                f"Fitness training research item {index}",
                f"https://publisher.example/article/{index}",
                now - index * 60,
            )
            for index in range(15)
        ]

        def fetch_source(url, source_name, limit=12):
            if "news.google.com" in url:
                return items
            raise HTTPError(url, 404, "Not Found", {}, BytesIO())

        fetch.side_effect = fetch_source
        result = research_engine.research_web_sources(
            "fitness training", platform="All platforms",
            freshness_days=7, limit=15,
        )
        self.assertEqual(len(result["results"]), 15)
        self.assertEqual(result["pipeline_diagnostics"]["items_received"], 15)
        self.assertEqual(result["pipeline_diagnostics"]["unique_items"], 15)
        self.assertEqual(result["pipeline_diagnostics"]["items_within_freshness_window"], 15)
        self.assertEqual(result["pipeline_diagnostics"]["items_scored_for_relevance"], 15)
        self.assertEqual(result["pipeline_diagnostics"]["items_returned"], 15)
        self.assertEqual(result["research_status"], "success")

    @patch("research_engine._fetch_feed")
    def test_reddit_endpoint_fallback_after_primary_http_404(self, fetch):
        def fetch_source(url, source_name, limit=12):
            if "news.google.com" in url:
                return []
            if "www.reddit.com" in url:
                raise HTTPError(url, 404, "Not Found", {}, BytesIO())
            return []

        fetch.side_effect = fetch_source
        result = research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=7
        )
        reddit_status = result["source_status"][-1]
        self.assertEqual(reddit_status["status"], "empty")
        self.assertTrue(reddit_status["fallback_used"])
        self.assertEqual(len(fetch.call_args_list), 3)

    @patch("research_engine._fetch_feed")
    def test_missing_dates_are_counted_and_not_returned_as_fresh(self, fetch):
        fetch.side_effect = [
            [dict(self.item(
                "Fitness article without date", "https://example.com/no-date"
            ), _sort_timestamp=None, published="Date not supplied")],
            [],
        ]
        result = research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=7
        )
        self.assertEqual(result["results"], [])
        self.assertEqual(result["pipeline_diagnostics"]["items_missing_publication_date"], 1)
        self.assertEqual(result["pipeline_diagnostics"]["items_with_unusable_publication_date"], 0)
        self.assertEqual(result["research_status"], "empty")

    @patch("research_engine._fetch_feed")
    def test_independent_source_urls_are_not_deduplicated(self, fetch):
        first = self.item("Same fitness report", "https://publisher-a.example/story")
        second = self.item(
            "Same fitness report",
            "https://publisher-b.example/story",
            source="Reddit public RSS",
        )

        def fetch_source(url, source_name, limit=12):
            if "news.google.com" in url:
                return [first]
            return [second]

        fetch.side_effect = fetch_source
        result = research_engine.research_web_sources(
            "fitness", platform="All platforms", freshness_days=7
        )
        self.assertEqual(
            {item["url"] for item in result["results"]},
            {first["url"], second["url"]},
        )
        self.assertEqual(result["pipeline_diagnostics"]["unique_items"], 2)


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
