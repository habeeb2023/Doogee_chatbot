from __future__ import annotations

import unittest
from pathlib import Path

from scraper.doogee_scraper.retrieval.products import (
    ProductFinder,
    extract_picture_count,
    is_generic_picture_subject,
    is_picture_request,
)
from scraper.doogee_scraper.prompts import sanitize_customer_answer, normalize_brand_voice


DB = Path(__file__).resolve().parents[1] / "data" / "doogee.sqlite"


class PictureRoutingTests(unittest.TestCase):
    def test_image_keyword_detected(self) -> None:
        self.assertTrue(is_picture_request("show me the image of DOOGEE V Max Plus"))
        self.assertTrue(is_picture_request("can u show me the images of three of DOogee's phones?"))

    def test_generic_subject_and_count(self) -> None:
        subject = "three of DOogee's phones"
        self.assertTrue(is_generic_picture_subject(subject))
        self.assertTrue(is_generic_picture_subject("Doogee's smartphone"))
        self.assertTrue(is_generic_picture_subject("smartphones"))
        self.assertEqual(extract_picture_count("show me images of three phones"), 3)

    def test_specific_product_picture(self) -> None:
        if not DB.exists():
            self.skipTest("database not scraped yet")
        finder = ProductFinder(DB)
        try:
            answer = finder.answer("show me the image of DOOGEE V Max Plus")
            self.assertIsNotNone(answer)
            assert answer is not None
            self.assertEqual(answer.get("handler"), "picture")
            self.assertTrue(answer.get("show_images"))
            self.assertGreater(len(answer.get("images") or []), 0)
            self.assertNotIn("I found 8 product(s)", answer.get("answer", ""))
        finally:
            finder.close()

    def test_generic_smartphone_picture(self) -> None:
        if not DB.exists():
            self.skipTest("database not scraped yet")
        finder = ProductFinder(DB)
        try:
            answer = finder.answer("can u show me images of Doogee's smartphone")
            self.assertIsNotNone(answer)
            assert answer is not None
            self.assertEqual(answer.get("handler"), "picture")
            self.assertTrue(answer.get("show_images"))
            self.assertGreaterEqual(len(answer.get("images") or []), 2)
            self.assertGreaterEqual(len(answer.get("products") or []), 2)
            self.assertNotIn("S cyber pro", answer.get("answer", ""))
        finally:
            finder.close()

    def test_generic_picture_without_history(self) -> None:
        if not DB.exists():
            self.skipTest("database not scraped yet")
        finder = ProductFinder(DB)
        try:
            answer = finder.answer("can u show me the images of three of DOogee's phones?")
            self.assertIsNotNone(answer)
            assert answer is not None
            self.assertEqual(answer.get("handler"), "picture")
            self.assertTrue(answer.get("images"))
        finally:
            finder.close()

    def test_sanitize_strips_citations_and_urls(self) -> None:
        raw = "Pages [1], [2], [3]: https://cdn.shopify.com/s/files/example.jpg"
        cleaned = sanitize_customer_answer(raw, strip_product_urls=True)
        self.assertNotIn("[1]", cleaned)
        self.assertNotIn("shopify.com", cleaned)

    def test_normalize_brand_voice(self) -> None:
        raw = "They've introduced some innovative products to their lineup."
        cleaned = normalize_brand_voice(raw)
        self.assertIn("We've introduced", cleaned)
        self.assertIn("our lineup", cleaned)
        self.assertNotIn("They've", cleaned)


if __name__ == "__main__":
    unittest.main()
