from __future__ import annotations

import unittest
from pathlib import Path

from scraper.doogee_scraper.retrieval.search import KnowledgeSearch
from scraper.doogee_scraper.retrieval.support import (
    compose_support_query,
    is_support_question,
    search_terms,
)


DB = Path(__file__).resolve().parents[1] / "data" / "doogee.sqlite"


class SupportRoutingTests(unittest.TestCase):
    def test_support_question_detection(self) -> None:
        self.assertTrue(is_support_question("Who can i contact for refund on a phone i bought and didnt ship"))
        self.assertTrue(is_support_question("unfortunately, i did receive the phone"))
        self.assertFalse(is_support_question("Best Doogee phone for outdoor adventures?"))

    def test_search_terms_drop_noise(self) -> None:
        terms = search_terms("Who can i contact for refund on a phone i bought and didnt ship")
        self.assertIn("refund", terms)
        self.assertNotIn("i", terms)
        self.assertNotIn("on", terms)

    def test_refund_query_retrieves_policy(self) -> None:
        if not DB.exists():
            self.skipTest("database not scraped yet")
        search = KnowledgeSearch(DB)
        try:
            query = compose_support_query(
                "Who can i contact for refund on a phone i bought and didnt ship"
            )
            results = search.keyword_search(query, limit=3, source_type="page")
            titles = " ".join(result.title.lower() for result in results)
            self.assertTrue(
                any(term in titles for term in ("refund", "return", "warranty")),
                titles,
            )
        finally:
            search.close()

    def test_clarification_query_includes_prior_support_turn(self) -> None:
        history = [
            {"role": "user", "content": "Who can i contact for refund on a phone i bought and didnt ship"},
            {"role": "assistant", "content": "Contact sale@doogee.com"},
        ]
        query = compose_support_query("unfortunately, i did receive the phone", history)
        self.assertIn("refund", query.lower())
        self.assertIn("receive the phone", query.lower())


if __name__ == "__main__":
    unittest.main()
