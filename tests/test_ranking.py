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

    def test_detects_list_requests(self):
        from scraper.doogee_scraper.retrieval.products import detect_list_request

        self.assertEqual(detect_list_request("can u list out all the tablets available from Doogee"), "tablet")
        self.assertEqual(detect_list_request("list of all the rugged phones from Doogee"), "rugged phone")
        self.assertIsNone(detect_list_request("what phones are good for hiking"))
        self.assertIsNone(detect_list_request("Tell me about Doogee V Max Plus"))

    def test_short_list_name(self):
        from scraper.doogee_scraper.retrieval.products import short_list_name

        self.assertEqual(short_list_name("DOOGEE V Max Plus 512GB Large Memory 22000mAh"), "DOOGEE V Max Plus")

    def test_uncovered_category(self):
        source = SimpleNamespace(title="Fire 6 Power", chunk_text="15500mAh", source_type="product")
        self.assertEqual(_uncovered_category("info on Doogee power station", [source]), "power station")
        self.assertEqual(_uncovered_category("Tell me about Doogee Home", []), "smart home product")
        self.assertIsNone(_uncovered_category("tell me about V Max Plus", []))


if __name__ == "__main__":
    unittest.main()
