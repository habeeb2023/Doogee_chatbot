from __future__ import annotations

import unittest
from pathlib import Path

from scraper.doogee_scraper.retrieval.products import (
    ProductFinder,
    is_link_request,
)


DB = Path(__file__).resolve().parents[1] / "data" / "doogee.sqlite"


class ProductLinkTests(unittest.TestCase):
    def test_link_request_detected(self) -> None:
        self.assertTrue(is_link_request("send me the link to the S118"))
        self.assertFalse(is_link_request("Best Doogee phone for outdoor adventures?"))

    def test_link_answer_includes_product_url(self) -> None:
        if not DB.exists():
            self.skipTest("database not scraped yet")
        finder = ProductFinder(DB)
        try:
            answer = finder.answer("send me the link to the S118")
            self.assertIsNotNone(answer)
            assert answer is not None
            self.assertEqual(answer.get("handler"), "product_link")
            self.assertIn("https://www.doogee.com/products/", answer.get("answer", ""))
            self.assertNotIn("don't have real-time access", answer.get("answer", "").lower())
        finally:
            finder.close()


if __name__ == "__main__":
    unittest.main()
