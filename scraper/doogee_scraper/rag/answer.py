from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import requests

from scraper.doogee_scraper.embeddings.ollama import OllamaEmbedder
from scraper.doogee_scraper.llm.ollama import OllamaChatClient
from scraper.doogee_scraper.retrieval.search import KnowledgeSearch, SearchResult


from scraper.doogee_scraper.i18n import normalize_language, t, trim_history_for_language, user_answer_directive
from scraper.doogee_scraper.prompts import customer_service_system_prompt, sanitize_customer_answer
from scraper.doogee_scraper.retrieval.support import (
    compose_support_query,
    is_support_question,
    support_focus_instruction,
)


@dataclass
class RagAnswer:
    question: str
    answer: str
    sources: list[SearchResult]

    @property
    def images(self) -> list[str]:
        seen: set[str] = set()
        images: list[str] = []
        for source in self.sources:
            for image in source.images:
                if image in seen:
                    continue
                seen.add(image)
                images.append(image)
        return images


class RagEngine:
    def __init__(
        self,
        db_path: Path,
        ollama_url: str,
        embedding_model: str,
        chat_model: str,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ) -> None:
        self.search = KnowledgeSearch(db_path)
        self.embedder = OllamaEmbedder(ollama_url, embedding_model)
        self.chat_client = OllamaChatClient(
            ollama_url,
            chat_model,
            temperature=temperature,
            top_p=top_p,
        )

    def close(self) -> None:
        self.search.close()

    def answer(
        self,
        question: str,
        limit: int = 6,
        tags: list[str] | None = None,
        source_type: str | None = None,
        max_context_chars: int = 900,
        history: list[dict[str, str]] | None = None,
        context_products: list[dict] | None = None,
        language: str | None = None,
    ) -> RagAnswer:
        lang = normalize_language(language, question)
        support_mode = is_support_question(question)
        retrieval_query = compose_support_query(question, history) if support_mode else question
        sources = self._retrieve(
            retrieval_query,
            limit=limit,
            tags=tags,
            source_type=source_type or ("page" if support_mode else None),
        )
        if not sources and not context_products:
            return RagAnswer(
                question=question,
                answer=t("rag_no_context", lang),
                sources=[],
            )
        missing = _uncovered_category(question, sources)
        if missing:
            return RagAnswer(
                question=question,
                answer=(
                    f"I don't have any information about a DOOGEE {missing} in our catalog, "
                    "so I'd rather not guess. You can check doogee.com or contact sale@doogee.com. "
                    "I'm happy to help with our phones and tablets instead."
                ),
                sources=[],
            )

        messages = build_chat_messages(
            question=question,
            sources=sources,
            max_context_chars=max_context_chars,
            history=history,
            context_products=None if support_mode else context_products,
            support_mode=support_mode,
            language=lang,
        )
        answer = sanitize_customer_answer(
            self.chat_client.chat_messages(messages),
            strip_product_urls=not _question_wants_urls(question),
        )
        return RagAnswer(question=question, answer=answer, sources=sources)

    def _retrieve(
        self,
        question: str,
        limit: int,
        tags: list[str] | None,
        source_type: str | None,
    ) -> list[SearchResult]:
        try:
            semantic_results = self.search.semantic_search(
                question,
                embedder=self.embedder,
                limit=limit,
                tags=tags,
                source_type=source_type,
            )
        except requests.RequestException:
            # Embedding model slow/unavailable (e.g. cold load): keyword search still works.
            semantic_results = []
        keyword_results = self.search.keyword_search(
            question,
            limit=limit,
            tags=tags,
            source_type=source_type,
        )
        return merge_results(semantic_results, keyword_results, limit=limit)


def merge_results(
    semantic_results: list[SearchResult],
    keyword_results: list[SearchResult],
    limit: int,
) -> list[SearchResult]:
    merged: list[SearchResult] = []
    seen: set[tuple[str, str, str]] = set()
    for result in [*semantic_results, *keyword_results]:
        key = (result.source_type, result.source_id, result.chunk_text[:120])
        if key in seen:
            continue
        seen.add(key)
        merged.append(result)
        if len(merged) >= limit:
            break
    return merged


def build_chat_messages(
    question: str,
    sources: list[SearchResult],
    max_context_chars: int = 900,
    history: list[dict[str, str]] | None = None,
    context_products: list[dict] | None = None,
    support_mode: bool = False,
    language: str = "en",
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [
        {"role": "system", "content": customer_service_system_prompt(language)}
    ]

    history_turns = trim_history_for_language(history or [], language, question)
    history_turns = history_turns[-4:] if support_mode else history_turns[-8:]
    for turn in history_turns:
        role = turn.get("role")
        content = str(turn.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    messages.append(
        {
            "role": "user",
            "content": build_user_prompt(
                question,
                sources,
                max_context_chars,
                context_products,
                support_mode=support_mode,
                history=history,
                language=language,
            ),
        }
    )
    return messages


def build_user_prompt(
    question: str,
    sources: list[SearchResult],
    max_context_chars: int = 900,
    context_products: list[dict] | None = None,
    support_mode: bool = False,
    history: list[dict[str, str]] | None = None,
    language: str = "en",
) -> str:
    context_blocks = []
    for index, source in enumerate(sources, start=1):
        tags = ", ".join(source.tags[:16])
        image_lines = "\n".join(f"Image: {image}" for image in source.images[:3])
        context_blocks.append(
            f"""Product/page: {source.title}
Type: {source.source_type}
URL: {source.source_url}
Tags: {tags}
{image_lines}
Content:
{source.chunk_text[:max_context_chars]}
"""
        )

    product_blocks = []
    for product in (context_products or [])[:3]:
        product_blocks.append(
            f"""- {product.get('title', 'Unknown product')}
  URL: {product.get('url', '')}
  Price: {product.get('price', 'unknown')}
  Availability: {product.get('availability', 'unknown')}
  Battery: {product.get('battery_mah', 'unknown')}mAh"""
        )

    product_section = ""
    if product_blocks:
        product_section = "Products recently discussed in this chat:\n" + "\n".join(product_blocks) + "\n\n"

    context_section = "\n".join(context_blocks) if context_blocks else "No additional website chunks were retrieved for this turn."

    support_section = ""
    if support_mode:
        support_section = support_focus_instruction(question, history) + "\n\n"

    return f"""Current question:
{question}

{support_section}{product_section}Official Doogee context:
{context_section}

{user_answer_directive(language)}
"""


_CATEGORY_TERMS = {
    "power station": r"power\s?stations?",
    "smart home product": r"(?:doogee\s+home\b|smart\s+home\b)",
    "solar panel": r"solar",
}


def _uncovered_category(question: str, sources: list[SearchResult]) -> str | None:
    """Name a product category the customer asked about that no retrieved chunk mentions."""
    for label, pattern in _CATEGORY_TERMS.items():
        if not re.search(pattern, question, re.I):
            continue
        if any(
            re.search(pattern, f"{s.title} {s.chunk_text}", re.I) and s.source_type == "product"
            for s in sources
        ):
            continue
        return label
    return None


def _question_wants_urls(question: str) -> bool:
    value = question.lower()
    return any(term in value for term in ("url", "link", "direct link", "http", "链接", "网址", "produktseite", "shopseite", "lien", "page produit"))
