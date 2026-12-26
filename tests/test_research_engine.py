import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from io import BytesIO
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import research_engine


class ResearchEngineTests(unittest.TestCase):
    @staticmethod
    def item(title, url, timestamp=None, source="Google News RSS — India", summary=""):
        timestamp = timestamp or datetime.now(timezone.utc).timestamp()
        return {
            "title": title,
            "url": url,
            "summary": summary,
            "published": "recent",
            "source": source,
            "publisher": "Publisher Example",
            "_sort_timestamp": timestamp,
        }

    @staticmethod
    def response(payload):
        response = BytesIO(payload)
        response.__enter__ = lambda self=response: self
        response.__exit__ = lambda *args: False
        return response

    @staticmethod
    def http_error(url, code, message):
        return HTTPError(url, code, message, {}, BytesIO())

    def test_clean_text_removes_markup_and_collapses_whitespace(self):
        self.assertEqual(
            research_engine._clean_text("<b>Muscle</b>  building &amp; strength"),
            "Muscle building & strength",
        )

    def test_published_value_parses_rfc822_date_and_converts_timezone(self):
        raw = format_datetime(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
        display, timestamp = research_engine._published_value(raw)
        self.assertEqual(display, "2026-12-20 12:00 UTC")
        self.assertIsNotNone(timestamp)
        display, timestamp = research_engine._published_value(
            "2026-01-02T03:04:05+05:30"
        )
        self.assertEqual(display, "2026-01-01 21:34 UTC")
        self.assertEqual(
            datetime.fromtimestamp(timestamp, timezone.utc),
            datetime(2026, 1, 1, 21, 34, 5, tzinfo=timezone.utc),
        )

    def test_missing_and_unusable_publication_dates_are_distinguished(self):
        self.assertEqual(research_engine._published_value("")[0], "Date not supplied")
        self.assertIsNone(research_engine._published_value("not a date")[1])
        self.assertEqual(research_engine._published_value("not a date")[0], "not a date")

    def test_freshness_filter_is_utc_and_enforces_cutoff(self):
        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        recent = self.item("recent", "https://example.test/recent", (now - timedelta(days=6)).timestamp())
        old = self.item("old", "https://example.test/old", (now - timedelta(days=8)).timestamp())
        future = self.item("future", "https://example.test/future", (now + timedelta(seconds=1)).timestamp())
        no_date = self.item("undated", "https://example.test/undated", None)
        no_date["_sort_timestamp"] = None
        self.assertEqual(
            [item["title"] for item in research_engine._fresh_items(
                [recent, old, future, no_date], 7, now
            )],
            ["recent"],
        )

    def test_bodybuilding_synonyms_match_and_generic_words_do_not(self):
        relevant = research_engine.relevance_assessment(
            "Fitness and bodybuilding",
            "New hypertrophy research on resistance training",
        )
        unrelated = research_engine.relevance_assessment(
            "Fitness and bodybuilding",
            "India fitness YouTube influencer profile",
        )
        self.assertGreaterEqual(relevant["score"], 40)
        self.assertIn("hypertrophy", relevant["matched_terms"])
        self.assertEqual(unrelated["score"], 0)
        self.assertFalse(unrelated["matched_terms"])

    def test_fitness_categories_include_specialized_queries(self):
        query_list = research_engine._search_queries(
            "Sports Nutrition", "All platforms"
        )
        self.assertEqual(query_list[0], "Sports Nutrition")
        self.assertIn("sports nutrition research", query_list)
        self.assertIn("nutrition for athletes", query_list)

    def test_relevant_exercise_science_articles_require_exercise_evidence(self):
        relevant = research_engine.relevance_assessment(
            "Exercise Science",
            "Exercise physiology trial measures resistance training adaptation",
        )
        relevant_without_label = research_engine.relevance_assessment(
            "Exercise Science",
            "Biomechanics study of physical activity",
        )
        relevant_variants = (
            "Progressive resistance exercise improves power",
            "Aerobic exercise adaptations in adults",
            "Hypertrophy following resistance exercise",
            "VO₂ max changes after endurance conditioning",
        )
        for title in relevant_variants:
            assessment = research_engine.relevance_assessment(
                "Exercise Science", title
            )
            self.assertGreaterEqual(assessment["score"], 40)
        self.assertGreaterEqual(relevant["score"], 40)
        self.assertGreaterEqual(relevant_without_label["score"], 40)
        self.assertTrue(
            any(
                term in relevant["matched_terms"]
                for term in ("exercise physiology", "resistance", "training")
            )
        )

    def test_exercise_science_rejects_unrelated_generic_words(self):
        unrelated = (
            "Health science research about global population trends",
            "India fitness and YouTube health science news",
            "Clinical research study on urban planning",
        )
        for title in unrelated:
            assessment = research_engine.relevance_assessment(
                "Exercise Science", title
            )
            self.assertEqual(assessment["score"], 0)
            self.assertFalse(assessment["matched_terms"])

    def test_exercise_science_rejects_research_or_study_only_articles(self):
        for title in (
            "New research released",
            "A study of community outcomes",
            "Health research and science update",
        ):
            assessment = research_engine.relevance_assessment(
                "Exercise Science", title
            )
            self.assertEqual(assessment["score"], 0)
            self.assertIn(
                "exercise-specific evidence",
                assessment["reason"],
            )

    def test_exercise_science_rejects_misleading_keyword_combinations(self):
        misleading = (
            "Science research combines health and fitness policy",
            "Study finds health and science trends in India",
            "Fitness research science study about entertainment",
            "Employee training and health study",
            "Stock options exercise for employees",
            "Endurance of the global economy",
        )
        for title in misleading:
            assessment = research_engine.relevance_assessment(
                "Exercise Science", title
            )
            self.assertEqual(assessment["score"], 0)

    @patch("research_engine._fetch_feed")
    def test_unrelated_exercise_science_items_cannot_pass_at_zero_threshold(self, fetch):
        fetch.return_value = [
            self.item(
                "Health research study on global science policy",
                "https://example.test/unrelated",
            )
        ]
        result = research_engine.research_web_sources(
            "Exercise Science",
            freshness_days=7,
            minimum_relevance=0,
        )
        self.assertEqual(result["results"], [])
        self.assertEqual(
            result["pipeline_diagnostics"]["items_rejected_by_relevance"],
            1,
        )

    def test_relevance_threshold_separates_label_and_acceptance(self):
        items = [self.item(
            "Resistance training increases strength",
            "https://example.test/strength",
        )]
        enriched = research_engine.enrich_research_results(
            items, "Strength Training", minimum_relevance=90
        )
        self.assertEqual(enriched[0]["relevance_label"], "High")
        self.assertFalse(enriched[0]["relevance_accepted"])
        self.assertIn("below minimum 90", enriched[0]["rejection_reason"])

    def test_empty_topic_returns_validation_error(self):
        result = research_engine.research_web_sources("   ")
        self.assertEqual(result["results"], [])
        self.assertIn("Enter a research topic.", result["errors"])

    @patch("research_engine._fetch_feed")
    def test_unrelated_articles_are_excluded_with_reason_and_counts(self, fetch):
        relevant = self.item(
            "Hypertrophy and resistance training evidence",
            "https://publisher.test/hypertrophy",
        )
        unrelated = self.item(
            "India fitness YouTube influencer profile",
            "https://publisher.test/influencer",
        )
        fetch.return_value = [relevant, unrelated]
        result = research_engine.research_web_sources(
            "Fitness and bodybuilding", platform="All platforms", freshness_days=7
        )
        self.assertEqual([item["url"] for item in result["results"]], [relevant["url"]])
        diagnostics = result["pipeline_diagnostics"]
        self.assertEqual(diagnostics["items_scored_for_relevance"], 2)
        self.assertEqual(diagnostics["items_rejected_by_relevance"], 1)
        self.assertIn("below minimum", diagnostics["rejected_items"][0]["rejection_reason"])
        self.assertEqual(diagnostics["items_returned"], 1)

    @patch("research_engine._fetch_feed")
    def test_pipeline_reports_high_medium_low_and_retry_diagnostics(self, fetch):
        items = [
            self.item("Strength training research program", "https://a.test/strong"),
            self.item("Powerlifting competition report", "https://a.test/medium"),
            self.item("Daily movement guide", "https://a.test/low"),
        ]

        def fake_fetch(url, source_name, limit=12, telemetry=None):
            telemetry["request_attempts"] = 1
            telemetry["retry_count"] = 1
            return items if "news.google.com" in url else []

        fetch.side_effect = fake_fetch
        result = research_engine.research_web_sources(
            "Strength Training", freshness_days=7
        )
        diagnostics = result["pipeline_diagnostics"]
        self.assertEqual(diagnostics["high_relevance_items"], 1)
        self.assertEqual(diagnostics["medium_relevance_items"], 1)
        self.assertEqual(diagnostics["low_relevance_items"], 1)
        self.assertEqual(diagnostics["items_rejected_by_relevance"], 1)
        self.assertGreater(diagnostics["retry_count"], 0)
        self.assertGreater(diagnostics["request_attempts"], 0)

    @patch("research_engine._fetch_feed")
    def test_normalized_duplicate_urls_are_removed(self, fetch):
        item = self.item(
            "Hypertrophy and resistance training evidence",
            "https://publisher.test/story/?utm_source=feed&id=1",
        )
        duplicate = dict(item, url="https://www.publisher.test/story?id=1#article")
        fetch.return_value = [item, duplicate]
        result = research_engine.research_web_sources(
            "Fitness and bodybuilding", freshness_days=7
        )
        self.assertEqual(len(result["results"]), 1)
        self.assertGreater(result["pipeline_diagnostics"]["items_removed_by_url_deduplication"], 0)

    @patch("research_engine._fetch_feed")
    def test_malformed_source_url_is_counted_and_does_not_abort_pipeline(self, fetch):
        malformed = self.item(
            "Cardio training research",
            "https://example.test:bad/story",
        )
        fetch.side_effect = lambda url, source_name, limit=12, telemetry=None: (
            [malformed] if "news.google.com" in url else []
        )
        result = research_engine.research_web_sources("cardio", freshness_days=7)
        diagnostics = result["pipeline_diagnostics"]
        self.assertEqual(result["results"], [])
        self.assertEqual(diagnostics["items_with_invalid_urls"], 1)
        self.assertEqual(diagnostics["items_removed_by_url_deduplication"], 0)

    @patch("research_engine.time.sleep")
    @patch("research_engine.urlopen")
    def test_http_429_retry_after_is_honored_and_retry_is_counted(self, urlopen_mock, sleep_mock):
        error = self.http_error("https://example.test/feed", 429, "Too Many Requests")
        error.headers = {"Retry-After": "2"}
        xml = b"""<rss><channel><item><title>Training</title>
        <link>https://example.test/story</link>
        <pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>"""
        telemetry = {}
        urlopen_mock.side_effect = [error, self.response(xml)]
        items = research_engine._fetch_feed(
            "https://example.test/feed", "Test", telemetry=telemetry
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(telemetry["request_attempts"], 2)
        self.assertEqual(telemetry["retry_count"], 1)
        sleep_mock.assert_called_once_with(2)
        self.assertEqual(urlopen_mock.call_args_list[0].kwargs["timeout"], 12)

    @patch("research_engine.time.sleep")
    @patch("research_engine.urlopen")
    def test_http_404_is_not_retried(self, urlopen_mock, sleep_mock):
        urlopen_mock.side_effect = self.http_error(
            "https://example.test/feed", 404, "Not Found"
        )
        with self.assertRaises(HTTPError):
            research_engine._fetch_feed("https://example.test/feed", "Test")
        self.assertEqual(urlopen_mock.call_count, 1)
        sleep_mock.assert_not_called()

    @patch("research_engine.time.sleep")
    @patch("research_engine.urlopen")
    def test_timeout_retries_are_bounded(self, urlopen_mock, sleep_mock):
        xml = b"<rss><channel></channel></rss>"
        telemetry = {}
        urlopen_mock.side_effect = [
            TimeoutError("slow"), TimeoutError("slow"), self.response(xml)
        ]
        self.assertEqual(
            research_engine._fetch_feed(
                "https://example.test/feed", "Test", telemetry=telemetry
            ),
            [],
        )
        self.assertEqual(urlopen_mock.call_count, 3)
        self.assertEqual(telemetry["retry_count"], 2)
        self.assertEqual(sleep_mock.call_args_list[0].args[0], 1)
        self.assertEqual(sleep_mock.call_args_list[1].args[0], 2)

    @patch("research_engine._fetch_feed")
    def test_reddit_404_falls_back_to_old_host_and_keeps_other_sources(self, fetch):
        relevant = self.item(
            "Hypertrophy resistance training discussion",
            "https://reddit.com/r/fitness/1",
            source="Reddit public RSS",
        )

        def fake_fetch(url, source_name, limit=12, telemetry=None):
            if "news.google.com" in url:
                raise self.http_error(url, 404, "Not Found")
            if "www.reddit.com" in url:
                raise self.http_error(url, 404, "Not Found")
            return [relevant] if "old.reddit.com" in url else []

        fetch.side_effect = fake_fetch
        result = research_engine.research_web_sources(
            "Fitness and bodybuilding", freshness_days=7
        )
        reddit_status = result["source_status"][-1]
        self.assertTrue(reddit_status["fallback_used"])
        self.assertEqual(reddit_status["status"], "success")
        self.assertEqual(result["results"][0]["source"], "Reddit public RSS")
        self.assertEqual(result["source_status"][0]["status"], "error")

    @patch("research_engine._fetch_feed")
    def test_partial_source_failure_and_empty_results_are_reported_truthfully(self, fetch):
        def fake_fetch(url, source_name, limit=12, telemetry=None):
            if "news.google.com" in url:
                raise URLError("unavailable")
            return []

        fetch.side_effect = fake_fetch
        result = research_engine.research_web_sources("Strength Training")
        self.assertEqual(result["results"], [])
        self.assertEqual(result["research_status"], "empty")
        self.assertEqual(result["source_status"][0]["status"], "error")
        self.assertEqual(result["source_status"][1]["status"], "empty")

    @patch("research_engine._fetch_feed")
    def test_all_sources_failing_is_an_error_not_an_empty_success(self, fetch):
        fetch.side_effect = self.http_error(
            "https://example.test/feed", 404, "Not Found"
        )
        result = research_engine.research_web_sources("Strength Training")
        self.assertEqual(result["research_status"], "error")
        self.assertFalse(result["results"])
        self.assertTrue(result["errors"])

    @patch("research_engine._fetch_feed")
    def test_missing_and_unusable_dates_are_counted_not_returned(self, fetch):
        missing = self.item(
            "Strength training study",
            "https://example.test/no-date",
        )
        missing["_sort_timestamp"] = None
        missing["published"] = "Date not supplied"
        unusable = self.item(
            "Resistance training research",
            "https://example.test/bad-date",
        )
        unusable["_sort_timestamp"] = None
        unusable["published"] = "unknown date"
        fetch.return_value = [missing, unusable]
        result = research_engine.research_web_sources(
            "Strength Training", freshness_days=7
        )
        diagnostics = result["pipeline_diagnostics"]
        self.assertFalse(result["results"])
        self.assertEqual(diagnostics["items_missing_publication_date"], 1)
        self.assertEqual(diagnostics["items_with_unusable_publication_date"], 1)

    def test_source_publisher_and_date_metadata_are_preserved(self):
        xml = b"""<rss><channel><item><title>Strength training study</title>
        <link>https://example.test/study</link>
        <source url="https://publisher.test">Publisher Example</source>
        <pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>"""
        with patch("research_engine.urlopen", return_value=self.response(xml)):
            parsed = research_engine._fetch_feed(
                "https://example.test/feed", "Google News RSS — India"
            )
        self.assertEqual(parsed[0]["publisher"], "Publisher Example")
        self.assertEqual(parsed[0]["publisher_url"], "https://publisher.test")
        self.assertEqual(parsed[0]["published"], "2026-12-20 12:00 UTC")

    @patch("research_engine._fetch_feed")
    def test_request_query_variants_and_relevance_threshold_are_applied(self, fetch):
        relevant = self.item(
            "Creatine evidence for sports nutrition",
            "https://publisher.test/creatine",
        )
        fetch.return_value = [relevant]
        result = research_engine.research_web_sources(
            "Fitness Supplements", freshness_days=7, minimum_relevance=90
        )
        self.assertEqual(result["queries"][0], "Fitness Supplements")
        self.assertGreater(len(result["queries"]), 1)
        self.assertFalse(result["results"])
        self.assertEqual(result["minimum_relevance"], 90)
        self.assertEqual(result["pipeline_diagnostics"]["items_rejected_by_relevance"], 1)

    def test_reddit_is_labeled_as_community_discussion(self):
        result = research_engine.source_assessment(
            "Reddit public RSS", "https://www.reddit.com/r/fitness"
        )
        self.assertEqual(result["source_type"], "Community discussion")

    def test_near_duplicate_headlines_are_flagged_without_dropping_them(self):
        items = [
            {"title": "Beginner resistance training program", "url": "https://a.test/1"},
            {"title": "Beginner resistance training program!", "url": "https://b.test/2"},
            {"title": "World news update", "url": "https://c.test/3"},
        ]
        result = research_engine.enrich_research_results(
            items, "Strength Training"
        )
        self.assertEqual(len(result), 3)
        self.assertTrue(result[0]["possible_duplicate"])
        self.assertTrue(result[1]["possible_duplicate"])
        self.assertFalse(result[2]["possible_duplicate"])


if __name__ == "__main__":
    unittest.main()
