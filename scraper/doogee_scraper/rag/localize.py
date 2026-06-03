from __future__ import annotations

from scraper.doogee_scraper.i18n import (
    answer_needs_localization,
    as_language_code,
    localize_system_prompt,
    localize_user_prompt,
    normalize_language,
)
from scraper.doogee_scraper.llm.ollama import OllamaChatClient
from scraper.doogee_scraper.prompts import sanitize_customer_answer


def localize_answer_if_needed(
    answer: str,
    language: str | None,
    question: str,
    *,
    ollama_url: str,
    chat_model: str,
    temperature: float = 0.2,
    top_p: float = 0.9,
) -> str:
    lang = normalize_language(language, question)
    if not answer_needs_localization(answer, lang):
        return answer

    client = OllamaChatClient(
        ollama_url,
        chat_model,
        temperature=temperature,
        top_p=top_p,
    )
    current = answer
    for _ in range(2):
        try:
            localized = client.chat_messages(
                [
                    {"role": "system", "content": localize_system_prompt(lang)},
                    {
                        "role": "user",
                        "content": localize_user_prompt(question, current, lang),
                    },
                ]
            )
            cleaned = sanitize_customer_answer(localized, strip_product_urls=True) or current
            if not answer_needs_localization(cleaned, lang):
                return cleaned
            current = cleaned
        except Exception:
            break
    return current
