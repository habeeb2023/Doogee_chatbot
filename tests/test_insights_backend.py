import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scraper.doogee_scraper import review_sources, reviews
from scraper.doogee_scraper.appsettings import AppSettings, mask
from scraper.doogee_scraper.insights import analyze, build_overview, parse_analysis, review_stats
from scraper.doogee_scraper.reportpdf import build_report_pdf, jpeg_size, text_width, wrap
from scraper.doogee_scraper.sentiment import classify, find_topics, text_sentiment

# A 1x1 progressive JPEG: enough for the writer to read its size and embed it.
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
)


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload, self.status_code = payload, status

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(str(self.status_code))


class SettingsTests(unittest.TestCase):
    def test_keys_are_saved_masked_and_never_returned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(Path(tmp) / "settings.json")
            settings.update({"keys": {"yelp": "SECRET-KEY-123456789"}, "models": {"reviews": "mistral:latest", "bogus": "x"}})
            public = json.dumps(settings.public())
            self.assertNotIn("SECRET-KEY", public)
            self.assertTrue(settings.public()["keys"]["yelp"]["saved"])
            self.assertEqual(settings.key("yelp"), "SECRET-KEY-123456789")
            self.assertEqual(settings.model_for("reviews"), "mistral:latest")
            self.assertEqual(settings.model_for("bogus"), "")

    def test_blank_key_keeps_saved_one_and_clear_removes_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(Path(tmp) / "settings.json")
            settings.update({"keys": {"yelp": "abc"}})
            settings.update({"keys": {"yelp": "   "}})
            self.assertEqual(settings.key("yelp"), "abc")
            settings.update({"clear_keys": ["yelp"]})
            self.assertEqual(settings.key("yelp"), "")

    def test_corrupt_file_is_treated_as_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{not json", encoding="utf-8")
            settings = AppSettings(path)
            self.assertEqual(settings.model_for("chat"), "")
            self.assertEqual(settings.yelp_location(), "United States")

    def test_mask(self) -> None:
        self.assertEqual(mask(""), "")
        self.assertEqual(mask("short"), "••••")
        self.assertEqual(mask("abcdefghijklmnop"), "••••mnop")


class SentimentTests(unittest.TestCase):
    def test_rating_beats_text(self) -> None:
        self.assertEqual(classify("terrible, awful", 5)["sentiment"], "positive")
        self.assertEqual(classify("great", 1)["sentiment"], "negative")
        self.assertEqual(classify("ok", 3)["sentiment"], "neutral")

    def test_text_and_negation(self) -> None:
        self.assertEqual(text_sentiment("Great battery, love it"), "positive")
        self.assertEqual(text_sentiment("Broke after a week, total waste"), "negative")
        self.assertEqual(text_sentiment("not good"), "negative")
        self.assertEqual(text_sentiment("It arrived on Tuesday"), "neutral")

    def test_topics(self) -> None:
        self.assertEqual(set(find_topics("Battery lasts days but the camera is poor")), {"Battery", "Camera"})
        self.assertEqual(find_topics("nothing relevant"), [])


class SourceTests(unittest.TestCase):
    def test_google_reviews_are_normalized(self) -> None:
        payload = {
            "places": [
                {
                    "displayName": {"text": "Doogee Store"},
                    "googleMapsUri": "https://maps/x",
                    "reviews": [
                        {"rating": 5, "text": {"text": "Great phone"}, "publishTime": "2026-10-01T10:00:00Z", "authorAttribution": {"displayName": "Ann"}}
                    ],
                }
            ]
        }
        with mock.patch.object(review_sources.requests, "post", return_value=FakeResponse(payload)):
            found = review_sources.google_reviews("doogee", "key")
        self.assertEqual((found[0]["text"], found[0]["rating"], found[0]["date"], found[0]["source"]), ("Great phone", 5, "2026-10-01", "Google"))

    def test_bad_key_gives_a_readable_error(self) -> None:
        response = FakeResponse({"error": {"message": "API key not valid"}}, status=403)
        with mock.patch.object(review_sources.requests, "post", return_value=response):
            with self.assertRaises(review_sources.SourceError) as ctx:
                review_sources.google_reviews("x", "bad")
        self.assertIn("API key not valid", str(ctx.exception))

    def test_yelp_fetches_reviews_per_business(self) -> None:
        def fake_get(url, **kwargs):
            if url.endswith("/businesses/search"):
                return FakeResponse({"businesses": [{"id": "b1", "name": "Phone Shop"}]})
            return FakeResponse({"reviews": [{"text": "Fast repair", "rating": 4, "time_created": "2026-09-02 10:00:00", "user": {"name": "Bo"}, "url": "https://y/r"}]})

        with mock.patch.object(review_sources.requests, "get", side_effect=fake_get):
            found = review_sources.yelp_reviews("doogee", "key", "Austin")
        self.assertEqual((found[0]["place"], found[0]["rating"], found[0]["date"]), ("Phone Shop", 4, "2026-09-02"))


class ReviewSearchTests(unittest.TestCase):
    def test_without_keys_reports_setup_and_keeps_link_results(self) -> None:
        link = {"title": "Doogee S200 review", "url": "u", "source": "X", "published": "", "date": "2026-10-01"}
        with mock.patch.object(reviews, "search_news", lambda *a, **k: [dict(link)]):
            data = reviews.search_reviews("Doogee S200")
        self.assertEqual(set(data["setup"]), {"Google", "Yelp", "Reddit"})
        self.assertTrue(all(item["kind"] == "page" and "sentiment" in item for item in data["reviews"]))

    def test_api_source_with_key_adds_text_reviews_and_replaces_link_twin(self) -> None:
        link = {"title": "Doogee page", "url": "u", "source": "X", "published": "", "date": ""}
        api = [{"title": "Doogee Store", "text": "Battery is great", "rating": 5, "date": "2026-10-01", "source": "Yelp", "platform": "yelp_api", "kind": "review"}]
        calls = []

        def fake_news(query, *a, **k):
            calls.append(query)
            return [dict(link)] if "yelp.com" in query or "trustpilot.com" in query else []

        with mock.patch.object(reviews, "search_news", fake_news), mock.patch.object(reviews.review_sources, "yelp_reviews", return_value=api):
            data = reviews.search_reviews("Doogee", keys={"yelp": "k"})
        self.assertEqual(data["with_text"], 1)
        self.assertEqual(data["reviews"][0]["topics"], ["Battery"])
        self.assertEqual([i["source"] for i in data["reviews"] if i["source"] == "Yelp"], ["Yelp"])  # link twin dropped
        self.assertTrue(any(i["source"] == "Trustpilot" for i in data["reviews"]))
        self.assertNotIn("Yelp", data["setup"])

    def test_failed_api_keeps_the_link_results_as_fallback(self) -> None:
        link = {"title": "Doogee on Yelp", "url": "u", "source": "X", "published": "", "date": ""}
        news = lambda query, *a, **k: [dict(link)] if "yelp.com" in query else []
        with mock.patch.object(reviews, "search_news", news), mock.patch.object(
            reviews.review_sources, "yelp_reviews", side_effect=review_sources.SourceError("403")
        ):
            data = reviews.search_reviews("Doogee", keys={"yelp": "bad"})
        self.assertEqual([i["kind"] for i in data["reviews"]], ["page"])
        self.assertIn("Yelp", data["errors"])

    def test_failing_api_is_reported_not_fatal(self) -> None:
        with mock.patch.object(reviews, "search_news", lambda *a, **k: []), mock.patch.object(
            reviews.review_sources, "google_reviews", side_effect=review_sources.SourceError("bad key")
        ):
            data = reviews.search_reviews("Doogee", keys={"google_places": "k"})
        self.assertEqual(data["errors"], {"Google": "bad key"})


class InsightsTests(unittest.TestCase):
    ITEMS = [
        {"title": "A", "text": "Battery great", "rating": 5, "sentiment": "positive", "topics": ["Battery"], "source": "Google", "date": "2026-10-03"},
        {"title": "B", "text": "Screen broke", "rating": 1, "sentiment": "negative", "topics": ["Screen"], "source": "Yelp", "date": "2026-10-09"},
        {"title": "C", "text": "", "rating": "", "sentiment": "neutral", "topics": [], "source": "Yelp", "date": ""},
    ]

    def test_review_stats(self) -> None:
        stats = review_stats(self.ITEMS)
        self.assertEqual((stats["total"], stats["with_text"], stats["average_rating"]), (3, 2, 3.0))
        self.assertEqual(stats["sentiment"], {"positive": 1, "neutral": 1, "negative": 1})
        self.assertEqual(stats["by_month"], {"2026-10": {"positive": 1, "neutral": 0, "negative": 1}})

    def test_overview_only_includes_datasets_with_data(self) -> None:
        overview = build_overview("doogee", None, self.ITEMS, [])
        self.assertEqual(set(overview), {"keyword", "reviews"})

    def test_parse_analysis_handles_wrapped_json_and_plain_text(self) -> None:
        parsed = parse_analysis('Sure! {"summary": "S", "highlights": ["a"], "suggestions": "do x"}')
        self.assertEqual((parsed["summary"], parsed["highlights"], parsed["suggestions"]), ("S", ["a"], ["do x"]))
        self.assertEqual(parse_analysis("just words")["summary"], "just words")

    def test_analyze_uses_llm_then_falls_back_to_rules(self) -> None:
        overview = build_overview("doogee", None, self.ITEMS, [])
        ok = analyze("reviews", "en", overview, lambda s, u: '{"summary": "Fine", "highlights": ["x"], "concerns": [], "suggestions": ["y"]}')
        self.assertEqual((ok["source"], ok["summary"]), ("llm", "Fine"))

        def boom(system, user):
            raise ConnectionError("ollama down")

        fallback = analyze("reviews", "en", overview, boom)
        self.assertEqual(fallback["source"], "rules")
        self.assertIn("ollama down", fallback["error"])
        self.assertTrue(fallback["highlights"])

    def test_analyze_with_no_data_does_not_call_the_model(self) -> None:
        def never(system, user):
            raise AssertionError("should not be called")

        self.assertEqual(analyze("report", "en", {"keyword": "x"}, never)["source"], "none")


class PdfTests(unittest.TestCase):
    def test_jpeg_size_and_wrapping(self) -> None:
        self.assertEqual(jpeg_size(TINY_JPEG), (1, 1))
        with self.assertRaises(ValueError):
            jpeg_size(b"nope")
        lines = wrap("word " * 80, 10, 200)
        self.assertTrue(all(text_width(line, 10) <= 200 for line in lines))
        self.assertTrue(all(text_width(line, 10) <= 200 for line in wrap("x" * 500, 10, 200)))

    def test_builds_a_pdf_with_images_text_and_non_latin_text(self) -> None:
        url = "data:image/jpeg;base64," + base64.b64encode(TINY_JPEG).decode()
        pdf = build_report_pdf(
            {
                "title": "Doogee Insights Report",
                "query": "Doogee V Max (test) \\ 开箱",
                "facts": [["Reviews", "34"], ["Positive", "60%"]],
                "overall": {"summary": "All good (mostly).", "highlights": ["a"], "concerns": [], "suggestions": ["b"]},
                "sections": [{"title": "Reviews", "images": [url, url, url], "facts": [["x", "1"]], "analysis": {"summary": "s"}}],
            }
        )
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
        self.assertGreaterEqual(pdf.count(b"/DCTDecode"), 3)

    def test_rejects_non_jpeg_images(self) -> None:
        with self.assertRaises(ValueError):
            build_report_pdf({"sections": [{"title": "x", "images": ["data:image/png;base64,AAAA"]}]})


if __name__ == "__main__":
    unittest.main()
