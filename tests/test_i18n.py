from __future__ import annotations

import unittest

from scraper.doogee_scraper.i18n import (
    answer_needs_localization,
    chat_model_for_language,
    contains_french,
    contains_german,
    detect_question_language,
    is_predominantly_english,
    is_predominantly_french,
    is_predominantly_german,
    normalize_language,
    system_prompt_language_rule,
    t,
    user_answer_directive,
)
from scraper.doogee_scraper.retrieval.products import is_link_request, is_picture_request


class I18nTests(unittest.TestCase):
    def test_normalize_language_prefers_explicit_value(self) -> None:
        self.assertEqual(normalize_language("zh", "hello"), "zh")
        self.assertEqual(normalize_language("de", "hello"), "de")
        self.assertEqual(normalize_language("en", "你好"), "zh")

    def test_normalize_language_follows_question_over_ui(self) -> None:
        travel = "Quel téléphone Doogee est le meilleur pour voyager ?"
        self.assertEqual(normalize_language("de", travel), "fr")
        self.assertEqual(normalize_language("en", travel), "fr")
        self.assertEqual(normalize_language("de", "Welches Doogee-Handy ist am besten zum Reisen?"), "de")

    def test_trim_history_on_language_switch(self) -> None:
        from scraper.doogee_scraper.i18n import trim_history_for_language

        history = [
            {"role": "user", "content": "Welches Handy hat den größten Akku?"},
            {"role": "assistant", "content": "Der V Max Plus hat einen großen Akku."},
        ]
        trimmed = trim_history_for_language(
            history,
            "de",
            "Quel téléphone Doogee est le meilleur pour voyager ?",
        )
        self.assertEqual(trimmed, [])

    def test_normalize_language_detects_chinese_question(self) -> None:
        self.assertEqual(normalize_language(None, "哪款手机电池最大？"), "zh")

    def test_normalize_language_detects_german_question(self) -> None:
        self.assertEqual(normalize_language(None, "Welches Doogee-Handy hat den größten Akku?"), "de")
        self.assertEqual(normalize_language(None, "Wie kann ich bestellen?"), "de")

    def test_normalize_language_detects_french_question(self) -> None:
        self.assertEqual(normalize_language(None, "Quel téléphone Doogee a la plus grande batterie ?"), "fr")
        self.assertEqual(normalize_language("fr", "hello"), "fr")

    def test_chinese_fallback_messages(self) -> None:
        self.assertIn("型号", t("picture_miss", "zh"))
        self.assertIn("官网", t("rag_no_context", "zh"))

    def test_german_fallback_messages(self) -> None:
        self.assertIn("Modellnamen", t("picture_miss", "de"))
        self.assertIn("Website", t("rag_no_context", "de"))

    def test_french_fallback_messages(self) -> None:
        self.assertIn("modèle", t("picture_miss", "fr").lower())
        self.assertIn("site", t("rag_no_context", "fr").lower())

    def test_system_prompt_language_rule(self) -> None:
        self.assertIn("简体中文", system_prompt_language_rule("zh"))
        self.assertIn("CRITICAL", system_prompt_language_rule("zh"))
        self.assertIn("Deutsch", system_prompt_language_rule("de"))
        self.assertIn("Français", system_prompt_language_rule("fr"))
        self.assertIn("English", system_prompt_language_rule("en"))

    def test_user_answer_directive_chinese(self) -> None:
        self.assertIn("简体中文", user_answer_directive("zh"))

    def test_user_answer_directive_german(self) -> None:
        self.assertIn("Deutsch", user_answer_directive("de"))

    def test_user_answer_directive_french(self) -> None:
        self.assertIn("français", user_answer_directive("fr").lower())

    def test_answer_needs_localization(self) -> None:
        self.assertTrue(answer_needs_localization("The V Max Plus has a large battery.", "zh"))
        self.assertFalse(answer_needs_localization("V Max Plus 电池很大。", "zh"))
        self.assertTrue(answer_needs_localization("The V Max Plus has a large battery.", "de"))
        self.assertFalse(answer_needs_localization("Der V Max Plus hat einen großen Akku.", "de"))
        self.assertTrue(answer_needs_localization("The V Max Plus has a large battery.", "fr"))
        self.assertFalse(answer_needs_localization("Le V Max Plus a une grande batterie.", "fr"))
        self.assertFalse(answer_needs_localization("English answer", "en"))
        mixed = (
            "Bonjour!\n\nYou're looking for our phone with the largest battery, n'est-ce pas? "
            "We have three options that come to mind."
        )
        self.assertTrue(answer_needs_localization(mixed, "fr"))

    def test_german_answer_needs_french_localization(self) -> None:
        german = (
            "Für einen Reisenden ist es wichtig, ein Telefon zu haben, das robust und langlebig ist. "
            "Wir empfehlen die DOOGEE S96GT mit 8000mAh Akku."
        )
        self.assertTrue(is_predominantly_german(german))
        self.assertFalse(is_predominantly_french(german))
        self.assertTrue(answer_needs_localization(german, "fr"))

    def test_french_answer_does_not_need_localization(self) -> None:
        french = "Pour voyager, nous recommandons le DOOGEE S96GT avec sa batterie de 8000 mAh."
        self.assertTrue(is_predominantly_french(french))
        self.assertFalse(answer_needs_localization(french, "fr"))

    def test_contains_german(self) -> None:
        self.assertTrue(contains_german("Größter Akku"))
        self.assertTrue(contains_german("Wie kann ich bestellen?"))

    def test_contains_french(self) -> None:
        self.assertTrue(contains_french("Quel téléphone a la plus grande batterie ?"))
        self.assertTrue(contains_french("Comment commander ?"))

    def test_chat_model_for_language(self) -> None:
        self.assertEqual(chat_model_for_language("zh"), "deepseek-r1")
        self.assertEqual(chat_model_for_language("en"), "llama3.2")
        self.assertEqual(chat_model_for_language("de"), "llama3.2")
        self.assertEqual(chat_model_for_language("fr"), "llama3.2")


class ChineseRoutingTests(unittest.TestCase):
    def test_chinese_picture_request(self) -> None:
        self.assertTrue(is_picture_request("请给我看看 V Max Plus 的图片"))
        self.assertTrue(is_picture_request("展示 DOOGEE S200 的照片"))

    def test_chinese_link_request(self) -> None:
        self.assertTrue(is_link_request("给我 V Max Plus 的购买链接"))
        self.assertTrue(is_link_request("V Max Plus 官网页面"))


class GermanRoutingTests(unittest.TestCase):
    def test_german_picture_request(self) -> None:
        self.assertTrue(is_picture_request("Zeig mir ein Bild vom DOOGEE V Max Plus"))
        self.assertTrue(is_picture_request("Foto vom S200 bitte"))

    def test_german_link_request(self) -> None:
        self.assertTrue(is_link_request("Link zur Produktseite vom V Max Plus"))
        self.assertTrue(is_link_request("Offizielle Shopseite für S118"))


class FrenchRoutingTests(unittest.TestCase):
    def test_french_picture_request(self) -> None:
        self.assertTrue(is_picture_request("Montre-moi une photo du DOOGEE V Max Plus"))
        self.assertTrue(is_picture_request("Image du S200 s'il vous plaît"))

    def test_french_link_request(self) -> None:
        self.assertTrue(is_link_request("Lien vers la page produit du V Max Plus"))
        self.assertTrue(is_link_request("Page officielle pour le S118"))


if __name__ == "__main__":
    unittest.main()
