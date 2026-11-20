import unittest
from types import SimpleNamespace

from scraper.doogee_scraper.rag.answer import _uncovered_category
from scraper.doogee_scraper.retrieval.products import detect_ranking_request


class RankingTests(unittest.TestCase):
    def test_detects_superlatives(self):
        self.assertEqual(detect_ranking_request("Which Doogee phone has the biggest battery?"), "battery")
        self.assertEqual(detect_ranking_request("what is the cheapest phone"), "price")

    def test_ignores_specific_product_questions(self):
        self.assertIsNone(detect_ranking_request("Tell me about Doogee V Max Plus"))
        self.assertIsNone(detect_ranking_request("phones with battery over 20000mah"))

    def test_uncovered_category(self):
        source = SimpleNamespace(title="Fire 6 Power", chunk_text="15500mAh", source_type="product")
        self.assertEqual(_uncovered_category("info on Doogee power station", [source]), "power station")
        self.assertEqual(_uncovered_category("Tell me about Doogee Home", []), "smart home product")
        self.assertIsNone(_uncovered_category("tell me about V Max Plus", []))


if __name__ == "__main__":
    unittest.main()
