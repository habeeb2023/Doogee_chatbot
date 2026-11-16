import csv
import io
import unittest
from unittest import mock

from scraper.doogee_scraper import reviews
from scraper.doogee_scraper.exporting import COLUMNS, review_rows, rows_to_csv


class RatingTests(unittest.TestCase):
    def test_reads_common_rating_phrases(self) -> None:
        self.assertEqual(reviews.parse_rating('DOOGEE is rated "Bad" with 1.6 / 5 on Trustpilot'), 1.6)
        self.assertEqual(reviews.parse_rating("Doogee S200 - 4.5 out of 5 stars"), 4.5)
        self.assertEqual(reviews.parse_rating("Great phone, 5 stars"), 5.0)
        self.assertEqual(reviews.parse_rating("Bewertung 3,5 von 5"), 3.5)

    def test_no_rating_or_out_of_range_is_none(self) -> None:
        self.assertIsNone(reviews.parse_rating("Doogee S200 review"))
        self.assertIsNone(reviews.parse_rating("Top 7 / 5 nonsense"))
        self.assertIsNone(reviews.parse_rating(""))


class SearchTests(unittest.TestCase):
    def fake_news(self, query, language, limit, start, end):
        if "yelp.com" in query:
            raise RuntimeError("boom")
        domain = query.split("site:")[1]
        return [
            {"title": f"Doogee S200 review on {domain}", "url": f"https://{domain}/1", "source": "X", "published": "2026-11-01", "date": "2026-11-01"},
            {"title": 'Other is rated "Poor" with 2.1 / 5', "url": f"https://{domain}/2", "source": "X", "published": "", "date": ""},
        ]

    def test_collects_every_platform_and_isolates_failures(self) -> None:
        with mock.patch.object(reviews, "search_news", self.fake_news):
            data = reviews.search_reviews("Doogee S200")
        sources = {item["source"] for item in data["reviews"]}
        self.assertNotIn("Yelp", sources)
        self.assertEqual(sources, {"Trustpilot", "Google Play", "Amazon", "Reddit", "Best Buy"})
        self.assertEqual(list(data["errors"]), ["Yelp"])
        self.assertTrue(all("match" in item and "score" in item for item in data["reviews"]))

    def test_platform_choice_and_rating_and_relevance(self) -> None:
        with mock.patch.object(reviews, "search_news", self.fake_news):
            data = reviews.search_reviews("Doogee S200", platforms=["trustpilot", "bogus"])
        self.assertEqual(data["platforms"], ["Trustpilot"])
        first, second = data["reviews"]
        self.assertEqual((first["match"], first["rating"]), ("exact", ""))
        self.assertEqual(second["rating"], 2.1)
        self.assertNotIn(second["match"], ("exact", "all"))

    def test_unknown_platforms_fall_back_to_all(self) -> None:
        with mock.patch.object(reviews, "search_news", self.fake_news):
            data = reviews.search_reviews("Doogee", platforms=["nope"])
        self.assertEqual(len(data["platforms"]), len(reviews.PLATFORMS))


class ExportTests(unittest.TestCase):
    def test_review_rows_carry_site_rating_and_match(self) -> None:
        rows = review_rows("Doogee", [{"title": "=BAD()", "source": "Yelp", "url": "u", "rating": 4.0, "match": "exact", "score": 90}])
        parsed = list(csv.DictReader(io.StringIO(rows_to_csv(rows).decode("utf-8-sig"))))
        self.assertEqual(list(parsed[0].keys()), COLUMNS)
        self.assertEqual((parsed[0]["type"], parsed[0]["source"], parsed[0]["rating"]), ("review", "Yelp", "4.0"))
        self.assertTrue(parsed[0]["title"].startswith("'="))  # formulas defused


if __name__ == "__main__":
    unittest.main()
