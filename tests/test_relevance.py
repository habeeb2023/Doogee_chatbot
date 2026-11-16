from __future__ import annotations

import unittest

from scraper.doogee_scraper.relevance import annotate, is_best_match, normalize, score_match


def match(keyword: str, title: str, source: str = "") -> str:
    return score_match(keyword, title, source)["match"]


class NormalizeTests(unittest.TestCase):
    def test_case_accents_and_punctuation_are_ignored(self) -> None:
        self.assertEqual(normalize("  Über-MAX!! "), "uber max")
        self.assertEqual(normalize("Doogee S200 (5G)"), "doogee s200 5g")
        self.assertEqual(normalize(None), "")


class TierTests(unittest.TestCase):
    def test_exact_phrase(self) -> None:
        self.assertEqual(match("doogee v max", "DOOGEE V Max Play review"), "exact")
        self.assertEqual(match("Doogee V Max", "Hands-on: Doogee V Max!"), "exact")

    def test_all_words_in_any_order(self) -> None:
        self.assertEqual(match("doogee v max", "The Max V from Doogee"), "all")

    def test_partial_and_none(self) -> None:
        self.assertEqual(match("doogee v max", "Doogee S200 rugged phone"), "partial")
        self.assertEqual(match("doogee v max", "Best laptops of 2026"), "none")

    def test_model_variants_are_not_exact_matches(self) -> None:
        # "S200X" is a different product from "S200": must not count as the same name.
        self.assertNotEqual(match("doogee s200", "Doogee S200X review"), "exact")
        self.assertEqual(match("doogee s200", "Doogee S200 Ultra review"), "exact")

    def test_accent_insensitive(self) -> None:
        self.assertEqual(match("uber akku", "Das Über-Akku Handy"), "exact")  # accents and the hyphen are ignored
        self.assertEqual(match("uber akku", "Akku: Handy für Über-Fans"), "all")

    def test_chinese_keyword_matches_without_spaces(self) -> None:
        self.assertEqual(match("手机", "智能手机评测"), "exact")
        self.assertEqual(match("手机", "笔记本电脑"), "none")

    def test_channel_named_after_keyword_is_a_weak_hint(self) -> None:
        self.assertEqual(match("doogee", "Unboxing the new rugged tablet", source="Doogee"), "partial")
        self.assertEqual(match("doogee", "Doogee unboxing", source="Doogee"), "exact")  # title wins

    def test_empty_keyword_matches_nothing(self) -> None:
        self.assertEqual(match("", "anything"), "none")
        self.assertEqual(match("!!!", "anything"), "none")


class OrderingTests(unittest.TestCase):
    def score(self, title: str) -> int:
        return score_match("doogee v max", title)["score"]

    def test_closer_names_score_higher(self) -> None:
        tight = self.score("Doogee V Max")
        padded = self.score("A very long and rambling video where we finally discuss the Doogee V Max at length")
        order = [tight, padded, self.score("Max V by Doogee"), self.score("Doogee S200"), self.score("Nothing related")]
        self.assertEqual(order, sorted(order, reverse=True))
        self.assertLess(order[0], 101)
        self.assertGreater(order[0], order[1] - 1)

    def test_every_tier_is_ranked_above_the_next(self) -> None:
        self.assertGreater(score_match("a b", "x a b y")["score"], score_match("a b", "b x a")["score"])
        self.assertGreater(score_match("a b", "b x a")["score"], score_match("a b", "a x")["score"])


class HelperTests(unittest.TestCase):
    def test_best_match_helper(self) -> None:
        self.assertTrue(is_best_match("exact"))
        self.assertTrue(is_best_match("all"))
        self.assertFalse(is_best_match("partial"))
        self.assertFalse(is_best_match(None))

    def test_annotate_uses_the_right_source_key(self) -> None:
        videos = [{"title": "Unboxing", "channel": "Doogee"}]
        annotate("doogee", videos, "channel")
        self.assertEqual(videos[0]["match"], "partial")
        news = [{"title": "Doogee V Max launched", "source": "TechRadar"}]
        annotate("doogee v max", news, "source")
        self.assertEqual(news[0]["match"], "exact")
        self.assertIn("score", news[0])


if __name__ == "__main__":
    unittest.main()
