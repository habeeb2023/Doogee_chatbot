from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from scraper.doogee_scraper.i18n import normalize_language, t
from scraper.doogee_scraper.normalizers.html import html_to_text


@dataclass
class ProductFilters:
    min_battery_mah: int | None = None
    max_price: float | None = None
    min_storage_gb: int | None = None
    needs_night_vision: bool = False
    released_since: str | None = None
    name_query: str | None = None
    context_handles: list[str] | None = None

    @property
    def has_filters(self) -> bool:
        return any(
            (
                self.min_battery_mah is not None,
                self.max_price is not None,
                self.min_storage_gb is not None,
                self.needs_night_vision,
                self.released_since is not None,
                self.name_query,
                self.context_handles,
            )
        )


@dataclass
class ProductCandidate:
    handle: str
    title: str
    url: str
    price: float | None
    availability: str
    battery_mah: int | None
    published_at: str
    tags: list[str]
    images: list[str]
    description: str


class ProductFinder:
    def __init__(self, db_path: Path) -> None:
        self.connection = sqlite3.connect(db_path)
        self.connection.row_factory = sqlite3.Row

    def close(self) -> None:
        self.connection.close()

    def answer(
        self,
        question: str,
        context_products: list[dict[str, Any]] | None = None,
        history: list[dict[str, Any]] | None = None,
        language: str | None = None,
    ) -> dict[str, Any] | None:
        lang = normalize_language(language, question)
        if is_picture_request(question):
            picture_answer = self._answer_picture_request(question, context_products, history, lang)
            if picture_answer is not None:
                return picture_answer
            return self._picture_not_found_answer(lang)

        if is_link_request(question):
            link_answer = self._answer_link_request(question, context_products, history, lang)
            if link_answer is not None:
                return link_answer

        ranking = detect_ranking_request(question)
        if ranking is not None:
            return self._answer_ranking(ranking, question, lang)

        list_category = detect_list_request(question)
        if list_category and not has_structured_filters(parse_product_filters(question)):
            return self._answer_list(list_category)

        filters = parse_product_filters(
            question,
            context_products=context_products,
            history=history,
        )
        if should_merge_filters_from_history(question, filters, history):
            filters = merge_cumulative_filters(filters, history)

        if refers_to_previous_products(question.lower()) and not filters.context_handles:
            filters.context_handles = self._handles_from_history(history)

        if not filters.has_filters:
            return None

        products = self.find(filters)
        if filters.name_query and not products:
            return None

        partial_matches = False
        if not products and has_structured_filters(filters):
            products = self.find_partial_matches(filters)
            partial_matches = bool(products)

        if is_conversational_product_question(question) and not has_structured_filters(filters):
            if not products:
                return None
            if is_availability_request(question):
                return self._availability_answer(products[0], lang)
            return None

        if filters.name_query and not has_structured_filters(filters) and not is_availability_request(question):
            return None

        return self._to_answer(question, filters, products, partial_matches=partial_matches, language=lang)

    def _answer_ranking(self, ranking: str, question: str, lang: str = "en") -> dict[str, Any]:
        """Answer "biggest battery" / "cheapest" from the catalog, never from the LLM."""
        wants_tablet = bool(re.search(r"\b(tablets?|tab)\b", question, re.I))
        candidates = [self._row_to_candidate(row) for row in self._product_rows()]
        pool = _products_in_category(candidates, "tablet" if wants_tablet else "phone")
        if ranking == "battery":
            pool = [c for c in pool if c.battery_mah]
            best = max((c.battery_mah or 0) for c in pool) if pool else 0
            top = sorted(
                (c for c in pool if c.battery_mah == best),
                key=lambda c: (c.price is None or c.price <= 0, c.price or 0),
            )
            noun = "tablet" if wants_tablet else "phone"
            lines = [
                f"The largest battery in our {noun} lineup is {best}mAh. "
                f"{len(top)} model{'s' if len(top) != 1 else ''} reach it:"
            ]
        else:
            pool = [c for c in pool if c.price and c.price > 0]
            top = sorted(pool, key=lambda c: c.price or 0)[:5]
            noun = "tablet" if wants_tablet else "phone"
            lines = [f"Our lowest-priced {noun} models right now:"]
        for product in top[:7]:
            price = f"${product.price:.2f}" if product.price and product.price > 0 else "price not listed"
            lines.append(
                f"- {short_product_title(product.title)} ({product.battery_mah or '?'}mAh, {price})"
            )
        if ranking == "battery":
            lines.append("Other models have smaller batteries; ask me about any specific one.")
        lines.append("Prices and availability can change, so confirm on the official product page.")
        return {
            "answer": "\n".join(lines),
            "sources": [candidate_to_source(p) for p in top[:5]],
            "products": [candidate_to_product(p) for p in top[:3]],
            "images": [],
            "show_images": False,
            "handler": "product_ranking",
        }

    def _answer_list(self, category: str) -> dict[str, Any]:
        """Complete, formatted catalog list straight from the database (no LLM, no invented specs)."""
        candidates = [self._row_to_candidate(row) for row in self._product_rows()]
        pool = _products_in_category(candidates, category)
        pool.sort(key=lambda c: (c.price is None or c.price <= 0, c.price or 0, c.title))
        label = {"tablet": "tablets", "phone": "phones", "rugged phone": "rugged phones"}[category]
        if not pool:
            return {
                "answer": f"I couldn't find any DOOGEE {label} in our catalog right now.",
                "sources": [], "products": [], "images": [], "show_images": False,
                "handler": "product_list",
            }
        lines = [f"Here are all {len(pool)} DOOGEE {label} in our store, from lowest to highest price:"]
        for product in pool:
            details = []
            if product.battery_mah:
                details.append(f"{product.battery_mah}mAh")
            details.append(f"${product.price:.2f}" if product.price and product.price > 0 else "price not listed")
            if normalize_availability(product.availability) == "sold_out":
                details.append("sold out")
            lines.append(f"- {short_list_name(product.title)} ({', '.join(details)})")
        lines.append("Tell me a model name for full details, or add a budget, battery size or feature to narrow the list. "
                     "Prices and availability can change, so confirm on the official product page.")
        return {
            "answer": "\n".join(lines),
            "sources": [candidate_to_source(p) for p in pool[:5]],
            "products": [candidate_to_product(p) for p in pool[:3]],
            "images": [],
            "show_images": False,
            "handler": "product_list",
        }

    def _picture_not_found_answer(self, lang: str = "en") -> dict[str, Any]:
        return {
            "answer": t("picture_miss", lang),
            "sources": [],
            "products": [],
            "images": [],
            "show_images": False,
            "handler": "picture_miss",
        }

    def _answer_picture_request(
        self,
        question: str,
        context_products: list[dict[str, Any]] | None,
        history: list[dict[str, Any]] | None,
        lang: str = "en",
    ) -> dict[str, Any] | None:
        limit = extract_picture_count(question, default=3)
        name_query = extract_picture_subject(question) or extract_name_query(question)
        is_generic = bool(name_query and is_generic_picture_subject(name_query))
        products: list[ProductCandidate] = []

        if name_query and not is_generic:
            matches = self.find(ProductFilters(name_query=name_query), limit=8)
            if matches:
                products = [pick_best_name_match(matches, name_query)]

        if not products and is_generic:
            if refers_to_previous_products(question.lower()):
                products = self._products_from_conversation(history, context_products, limit=limit)
            if not products:
                products = self._featured_products(limit=limit)

        if not products and refers_to_previous_products(question.lower()) and context_products:
            products = self._products_from_context_products(context_products, limit=limit)

        if not products:
            products = self._products_from_conversation(history, context_products, limit=limit)

        if not products and is_generic:
            products = self._featured_products(limit=limit)

        if not products:
            return None

        return self._picture_answer(products[:limit], lang)

    def _answer_link_request(
        self,
        question: str,
        context_products: list[dict[str, Any]] | None,
        history: list[dict[str, Any]] | None,
        lang: str = "en",
    ) -> dict[str, Any] | None:
        name_query = extract_link_subject(question) or extract_name_query(question)
        products: list[ProductCandidate] = []

        if name_query:
            matches = self.find(ProductFilters(name_query=name_query), limit=8)
            if matches:
                products = [pick_best_name_match(matches, name_query)]

        if not products and context_products:
            products = self._products_from_context_products(context_products, limit=1)

        if not products:
            for name in names_from_history(history):
                matches = self.find(ProductFilters(name_query=name), limit=1)
                if matches:
                    products = matches
                    break

        if not products:
            return None

        return self._link_answer(products[0], lang)

    def _link_answer(self, product: ProductCandidate, lang: str = "en") -> dict[str, Any]:
        short = short_product_title(product.title)
        return {
            "answer": t("product_link", lang, product=short, url=product.url),
            "sources": [candidate_to_source(product)],
            "products": [candidate_to_product(product)],
            "images": [],
            "show_images": False,
            "handler": "product_link",
        }

    def _featured_products(self, limit: int = 3) -> list[ProductCandidate]:
        candidates = [self._row_to_candidate(row) for row in self._product_rows()]
        phones = [
            candidate
            for candidate in candidates
            if candidate.images and re.search(r"\b(phone|rugged)\b", candidate.title, re.I)
        ]
        phones.sort(
            key=lambda item: (
                -(item.battery_mah or 0),
                item.price is None or item.price <= 0,
                item.price if item.price and item.price > 0 else 999999,
            )
        )
        return phones[:limit]

    def _products_from_context_products(
        self,
        context_products: list[dict[str, Any]] | None,
        limit: int = 3,
    ) -> list[ProductCandidate]:
        handles: list[str] = []
        for product in context_products or []:
            handle = str(product.get("source_id") or product.get("handle") or "")
            if handle:
                handles.append(handle)
        if not handles:
            return []
        return self.find(ProductFilters(context_handles=handles[:limit]), limit=limit)

    def _products_from_conversation(
        self,
        history: list[dict[str, Any]] | None,
        context_products: list[dict[str, Any]] | None,
        limit: int = 3,
    ) -> list[ProductCandidate]:
        products = self._products_from_context_products(context_products, limit=limit)
        if products:
            return products

        seen_handles: set[str] = set()
        collected: list[ProductCandidate] = []
        for name in names_from_history(history):
            matches = self.find(ProductFilters(name_query=name), limit=1)
            if not matches:
                continue
            product = matches[0]
            if product.handle in seen_handles:
                continue
            seen_handles.add(product.handle)
            collected.append(product)
            if len(collected) >= limit:
                break
        return collected

    def find_partial_matches(self, filters: ProductFilters, limit: int = 5) -> list[ProductCandidate]:
        candidates = [self._row_to_candidate(row) for row in self._product_rows()]
        scored: list[tuple[int, ProductCandidate]] = []
        for candidate in candidates:
            score = score_product_against_filters(candidate, filters)
            if score > 0:
                scored.append((score, candidate))
        scored.sort(
            key=lambda item: (
                -item[0],
                item[1].price is None or item[1].price <= 0,
                item[1].price if item[1].price and item[1].price > 0 else 999999,
            )
        )
        return [product for _, product in scored[:limit]]

    def _handles_from_history(self, history: list[dict[str, Any]] | None) -> list[str]:
        for turn in reversed(history or []):
            if turn.get("role") != "assistant":
                continue
            for name in extract_product_names_from_text(str(turn.get("content") or "")):
                matches = self.find(ProductFilters(name_query=name), limit=1)
                if matches:
                    return [matches[0].handle]
            break
        return []

    def _picture_answer(self, products: list[ProductCandidate], lang: str = "en") -> dict[str, Any]:
        if len(products) == 1:
            product = products[0]
            short = short_product_title(product.title)
            if product.images:
                answer = t("picture_single", lang, product=short)
            else:
                answer = t("picture_single_no_image", lang, product=short)
            return {
                "answer": answer,
                "sources": [candidate_to_source(product)],
                "products": [candidate_to_product(product)],
                "images": product.images[:6],
                "show_images": True,
                "handler": "picture",
            }

        images = unique_images(products)
        labels = ", ".join(short_product_title(product.title) for product in products[:3])
        answer = t("picture_multi", lang, products=labels)
        return {
            "answer": answer,
            "sources": [candidate_to_source(product) for product in products[:3]],
            "products": [candidate_to_product(product) for product in products[:3]],
            "images": images[:8],
            "show_images": True,
            "handler": "picture",
        }

    def _availability_answer(self, product: ProductCandidate, lang: str = "en") -> dict[str, Any]:
        short = short_product_title(product.title)
        price = f"${product.price:.2f}" if product.price and product.price > 0 else None
        availability = normalize_availability(product.availability)

        if availability == "in_stock":
            answer = t("availability_in_stock", lang, product=short)
        elif availability == "sold_out":
            answer = t("availability_sold_out", lang, product=short)
        else:
            answer = t(
                "availability_other",
                lang,
                product=short,
                status=availability.replace("_", " "),
            )

        if price:
            answer += t("availability_price", lang, price=price)
        answer += t("availability_disclaimer", lang)

        return {
            "answer": answer,
            "sources": [candidate_to_source(product)],
            "products": [candidate_to_product(product)],
            "images": [],
            "show_images": False,
        }

    def find(self, filters: ProductFilters, limit: int = 8) -> list[ProductCandidate]:
        rows = self._product_rows(filters.context_handles)
        candidates = [self._row_to_candidate(row) for row in rows]
        matches = [candidate for candidate in candidates if product_matches(candidate, filters)]

        if filters.name_query:
            matches.sort(key=lambda item: name_score(item.title, filters.name_query), reverse=True)
        else:
            matches.sort(
                key=lambda item: (
                    item.price is None or item.price <= 0,
                    item.price if item.price and item.price > 0 else 999999,
                    -(item.battery_mah or 0),
                )
            )
        return matches[:limit]

    def _product_rows(self, handles: list[str] | None = None) -> list[sqlite3.Row]:
        params: list[Any] = []
        where = ""
        if handles:
            placeholders = ",".join("?" for _ in handles)
            where = f"WHERE handle IN ({placeholders})"
            params.extend(handles)
        return list(
            self.connection.execute(
                f"""
                SELECT handle, title, source_url, price, availability, raw_json, description
                FROM products
                {where}
                """,
                params,
            )
        )

    def _row_to_candidate(self, row: sqlite3.Row) -> ProductCandidate:
        raw = json.loads(row["raw_json"] or "{}")
        text = " ".join(
            part
            for part in (
                row["title"] or "",
                row["description"] or "",
                html_to_text(raw.get("body_html") or ""),
                " ".join(raw.get("tags") or []),
            )
            if part
        )
        tags = [
            tag_row["tag"]
            for tag_row in self.connection.execute(
                "SELECT tag FROM tags WHERE source_type = 'product' AND source_id = ?",
                (row["handle"],),
            )
        ]
        images = [
            image_row["url"]
            for image_row in self.connection.execute(
                """
                SELECT url
                FROM images
                WHERE source_type = 'product' AND source_id = ?
                ORDER BY id
                LIMIT 5
                """,
                (row["handle"],),
            )
        ]
        return ProductCandidate(
            handle=row["handle"],
            title=row["title"],
            url=row["source_url"],
            price=row["price"],
            availability=row["availability"],
            battery_mah=extract_battery_mah(text),
            published_at=raw.get("published_at") or raw.get("created_at") or "",
            tags=tags,
            images=images,
            description=row["description"] or "",
        )

    def _to_answer(
        self,
        question: str,
        filters: ProductFilters,
        products: list[ProductCandidate],
        partial_matches: bool = False,
        language: str = "en",
    ) -> dict[str, Any]:
        if is_picture_request(question):
            picture = self._answer_picture_request(question, None, None, language)
            if picture:
                return picture
            return self._picture_not_found_answer(language)

        if not products:
            return {
                "answer": no_match_message(filters, language),
                "sources": [],
                "products": [],
                "images": [],
                "filters": filters_to_dict(filters),
                "needs_llm_summary": has_structured_filters(filters),
            }

        if partial_matches:
            intro = (
                f"No DOOGEE phone matches every requirement ({describe_filters(filters)}). "
                f"Here are the closest official options:"
            )
        else:
            intro = intro_message(filters, len(products), language)
        lines = [intro]
        for index, product in enumerate(products[:5], start=1):
            price = f"${product.price:.2f}" if product.price and product.price > 0 else "price not listed"
            battery = f"{product.battery_mah}mAh" if product.battery_mah else "battery not found"
            storage = extract_storage_gb(f"{product.title} {product.description}")
            storage_text = f"{storage}GB" if storage else "storage not found"
            release = product.published_at[:10] if product.published_at else "release date not found"
            night = "yes" if "night vision" in f"{product.title} {product.description}".lower() else "not listed"
            lines.append(
                f"{index}. {product.title}\n"
                f"   Price: {price}\n"
                f"   Battery: {battery}\n"
                f"   Storage: {storage_text}\n"
                f"   Night vision: {night}\n"
                f"   Availability: {product.availability}\n"
                f"   Published/release date found: {release}"
            )
        lines.append("Prices and availability can change, so confirm on the official product page.")

        return {
            "answer": "\n\n".join(lines),
            "sources": [candidate_to_source(product) for product in products[:5]],
            "products": [candidate_to_product(product) for product in products[:3]],
            "images": [],
            "filters": filters_to_dict(filters),
            "needs_llm_summary": has_structured_filters(filters),
            "partial_matches": partial_matches,
        }


_ACCESSORY_RE = re.compile(
    r"keyboard|pencil|stylus|\bpen\b|accessor|charger|charging stand|\bstand\b|speaker|watch|"
    r"\bmouse\b|\bkit\b|\bfilm\b|\bcase\b|warranty|blind box|\bgift\b|^difference$",
    re.I,
)


def _is_accessory(product: ProductCandidate) -> bool:
    return bool(_ACCESSORY_RE.search(product.title))


def _is_tablet(product: ProductCandidate) -> bool:
    return bool(re.search(r"\b(tablet|tab\s?\w*)\b", product.title, re.I)) and "phone" not in product.title.lower()


def _products_in_category(candidates: list[ProductCandidate], category: str) -> list[ProductCandidate]:
    """category: tablet | phone | rugged phone. Accessories never count."""
    pool = [c for c in candidates if not _is_accessory(c)]
    if category == "tablet":
        return [c for c in pool if _is_tablet(c)]
    phones = [c for c in pool if not _is_tablet(c) and (c.battery_mah or "phone" in c.title.lower())]
    if category == "rugged phone":
        return [c for c in phones if "rugged" in f"{c.title} {c.description} {' '.join(c.tags)}".lower()]
    return phones


_SHORT_STOP_RE = re.compile(
    r'^(?:\d{2,}(?:\.\d+)?(?:mah|gb|zoll|inch|"|\'\'|w|mm)?|\d+(?:\.\d+)?(?:mah|gb|zoll|inch|w|mm)|'
    r"android|rugged|large|dimensity|helio|unisoc|massive|elegant|ultra-thin|high|thermal|5g|4g|ai|"
    r"with|for|smart|\d+\+\d+gb?|\d+gb\+.*)$",
    re.I,
)


def short_list_name(title: str) -> str:
    """Trim SEO-style titles down to the model name ('DOOGEE V Max 22000mAh Large...' -> 'DOOGEE V Max')."""
    words = re.sub(r"^\[[^\]]*\]\s*", "", title).split()
    kept: list[str] = []
    for word in words:
        if kept and _SHORT_STOP_RE.match(word.strip(",")):
            break
        kept.append(word)
    name = " ".join(kept)
    return name if len(kept) >= 2 else short_product_title(title)


_LIST_CATEGORIES = (
    ("rugged phone", r"rugged\s+(?:smart)?phones?|rugged\s+(?:devices?|models?)"),
    ("tablet", r"tablets?"),
    ("phone", r"(?:smart)?phones?|models?"),
)
_LIST_CUE_RE = re.compile(
    r"\b(list|all|every|complete|full|lineup|line-up|range|catalog(?:ue)?|show me|what .{0,25}(?:have|offer|sell)|"
    r"which .{0,25}(?:have|offer|sell)|available|tell me about|information on|info on)\b",
    re.I,
)
_LIST_BLOCK_RE = re.compile(r"\b(best|recommend|suggest|should|compare|versus|vs|good for|better|cheapest|biggest|largest)\b", re.I)


def detect_list_request(question: str) -> str | None:
    """Return the category ('tablet' | 'phone' | 'rugged phone') when the customer wants a catalog list."""
    value = question.lower()
    if _LIST_BLOCK_RE.search(value) or not _LIST_CUE_RE.search(value):
        return None
    if extract_name_query_specific(question):
        return None
    for category, pattern in _LIST_CATEGORIES:
        if re.search(rf"\b(?:{pattern})\b", value):
            return category
    return None


def extract_name_query_specific(question: str) -> str | None:
    """A real model name (V Max Plus, Blade20 Pro, S200...), not the bare word 'tab'."""
    match = re.search(
        r"\b(v\s*max(?:\s*(?:plus|pro|play|lr|2|s))?|blade\s?\d+\s*(?:pro|max|ultra|turbo|play|energy)?|"
        r"s\d+\s*(?:ultra|plus|pro|gt|x|max)?|v\d+\s*pro|fire\s*\d+|tab\s+[a-z]\d+|[tu]\d+\w*|r\d+\w*)\b",
        question,
        re.I,
    )
    return match.group(0) if match else None


def detect_ranking_request(question: str) -> str | None:
    """Return 'battery' or 'price' for superlative questions, else None."""
    value = question.lower()
    if extract_name_query(question) and not re.search(r"\b(biggest|largest|best|cheapest)\b", value):
        return None
    if re.search(r"\b(biggest|largest|highest|longest|most|best|max(?:imum)?)\b[^?.]{0,25}\bbatter", value):
        return "battery"
    if re.search(r"\bbatter\w*\b[^?.]{0,25}\b(biggest|largest|highest|longest)\b", value):
        return "battery"
    if re.search(r"\b(cheapest|lowest[- ]priced?|least expensive|most affordable)\b", value):
        return "price"
    return None


def parse_product_filters(
    question: str,
    context_products: list[dict[str, Any]] | None = None,
    history: list[dict[str, Any]] | None = None,
) -> ProductFilters:
    value = question.lower()
    filters = ProductFilters()

    battery_match = re.search(r"(?:at\s*least|minimum|min|over|above|>=?)\s*(\d{4,5})\s*mah", value)
    if not battery_match:
        battery_match = re.search(r"(\d{4,5})\s*mah", value)
    if battery_match:
        filters.min_battery_mah = int(battery_match.group(1))

    price_match = re.search(
        r"(?:less than|under|below|costs? less than|cheaper than)\s*(?:\$|usd|eur|€)?\s*(\d+(?:\.\d+)?)",
        value,
    )
    if not price_match:
        price_match = re.search(r"(?:\$|usd|eur|€)\s*(\d+(?:\.\d+)?)", value)
    if price_match:
        filters.max_price = float(price_match.group(1))

    if "night vision" in value or "bight vision" in value:
        filters.needs_night_vision = True

    storage_match = re.search(
        r"(?:at\s*least|minimum|min|over|above|>=?)\s*(\d{2,4})\s*gb",
        value,
    )
    if not storage_match:
        storage_match = re.search(r"(\d{2,4})\s*gb(?:\s*(?:memory|storage|rom|internal))?", value)
    if storage_match:
        filters.min_storage_gb = int(storage_match.group(1))

    if "november last year" in value:
        current_year = datetime.now().year
        filters.released_since = f"{current_year - 1}-11-01"

    name_query = extract_name_query(question)
    if name_query:
        filters.name_query = name_query

    context_handles = resolve_context_handles(question, context_products)
    if context_handles:
        filters.context_handles = context_handles

    return filters


def product_matches(product: ProductCandidate, filters: ProductFilters) -> bool:
    text = f"{product.title} {product.description} {' '.join(product.tags)}".lower()
    if filters.context_handles and product.handle not in filters.context_handles:
        return False
    if filters.name_query and name_score(product.title, filters.name_query) <= 0:
        return False
    if filters.min_battery_mah is not None and (product.battery_mah or 0) < filters.min_battery_mah:
        return False
    if filters.max_price is not None:
        if product.price is None or product.price <= 0 or product.price > filters.max_price:
            return False
    if filters.needs_night_vision and "night vision" not in text and "night_vision" not in text:
        return False
    if filters.min_storage_gb is not None:
        storage = extract_storage_gb(text)
        if storage is None or storage < filters.min_storage_gb:
            return False
    if filters.released_since and normalize_date(product.published_at) < filters.released_since:
        return False
    return True


def score_product_against_filters(product: ProductCandidate, filters: ProductFilters) -> int:
    text = f"{product.title} {product.description} {' '.join(product.tags)}".lower()
    score = 0
    if filters.min_battery_mah is not None:
        if (product.battery_mah or 0) >= filters.min_battery_mah:
            score += 1
    if filters.max_price is not None:
        if product.price and 0 < product.price <= filters.max_price:
            score += 1
    if filters.min_storage_gb is not None:
        storage = extract_storage_gb(text)
        if storage is not None and storage >= filters.min_storage_gb:
            score += 1
    if filters.needs_night_vision:
        if "night vision" in text or "night_vision" in text:
            score += 1
    if filters.released_since is not None:
        if normalize_date(product.published_at) >= filters.released_since:
            score += 1
    return score


def extract_battery_mah(text: str) -> int | None:
    matches = [int(match) for match in re.findall(r"(\d{4,5})\s*mah", text.lower())]
    return max(matches) if matches else None


def extract_storage_gb(text: str) -> int | None:
    matches = [int(match) for match in re.findall(r"(\d{2,4})\s*gb", text.lower())]
    return max(matches) if matches else None


def is_refinement_query(question: str) -> bool:
    value = question.lower()
    return any(
        phrase in value
        for phrase in (
            " also",
            "also ",
            " too",
            " as well",
            "and need",
            "still need",
            "must have",
            "must include",
            "with night",
            "need night",
            "add ",
        )
    )


def should_merge_filters_from_history(
    question: str,
    current: ProductFilters,
    history: list[dict[str, Any]] | None,
) -> bool:
    if not history:
        return False
    if is_refinement_query(question):
        return True
    past = filters_from_history(history)
    if not has_structured_filters(past):
        return False
    if count_structured_filters(current) < count_structured_filters(past):
        return True
    return False


def filters_from_history(history: list[dict[str, Any]] | None) -> ProductFilters:
    merged = ProductFilters()
    for turn in history or []:
        if turn.get("role") != "user":
            continue
        past = parse_product_filters(str(turn.get("content") or ""))
        merged = merge_filter_fields(merged, past)
    return merged


def merge_cumulative_filters(current: ProductFilters, history: list[dict[str, Any]] | None) -> ProductFilters:
    merged = filters_from_history(history)
    return merge_filter_fields(merged, current)


def merge_filter_fields(base: ProductFilters, addition: ProductFilters) -> ProductFilters:
    if addition.min_battery_mah is not None:
        base.min_battery_mah = (
            max(base.min_battery_mah, addition.min_battery_mah)
            if base.min_battery_mah is not None
            else addition.min_battery_mah
        )
    if addition.max_price is not None:
        base.max_price = (
            min(base.max_price, addition.max_price)
            if base.max_price is not None
            else addition.max_price
        )
    if addition.min_storage_gb is not None:
        base.min_storage_gb = (
            max(base.min_storage_gb, addition.min_storage_gb)
            if base.min_storage_gb is not None
            else addition.min_storage_gb
        )
    if addition.needs_night_vision:
        base.needs_night_vision = True
    if addition.released_since is not None:
        base.released_since = addition.released_since
    if addition.name_query and not base.name_query:
        base.name_query = addition.name_query
    if addition.context_handles and not base.context_handles:
        base.context_handles = addition.context_handles
    return base


def count_structured_filters(filters: ProductFilters) -> int:
    count = 0
    if filters.min_battery_mah is not None:
        count += 1
    if filters.max_price is not None:
        count += 1
    if filters.min_storage_gb is not None:
        count += 1
    if filters.needs_night_vision:
        count += 1
    if filters.released_since is not None:
        count += 1
    return count


def filters_to_dict(filters: ProductFilters) -> dict[str, Any]:
    return {
        "min_battery_mah": filters.min_battery_mah,
        "max_price": filters.max_price,
        "min_storage_gb": filters.min_storage_gb,
        "needs_night_vision": filters.needs_night_vision,
        "released_since": filters.released_since,
    }


def describe_filters(filters: ProductFilters) -> str:
    parts: list[str] = []
    if filters.min_battery_mah is not None:
        parts.append(f"battery at least {filters.min_battery_mah}mAh")
    if filters.max_price is not None:
        parts.append(f"price under ${filters.max_price:g}")
    if filters.min_storage_gb is not None:
        parts.append(f"at least {filters.min_storage_gb}GB storage")
    if filters.needs_night_vision:
        parts.append("night vision")
    if filters.released_since:
        parts.append(f"released since {filters.released_since}")
    return ", ".join(parts) if parts else "your requirements"


def extract_picture_subject(question: str) -> str | None:
    value = normalize_customer_question(question)
    patterns = [
        r"show me (?:an? )?(?:the )?(?:picture|photo|image|pic)s? (?:of )?(?:the )?(.+)",
        r"(?:send|display|see) (?:an? )?(?:the )?(?:picture|photo|image|pic)s? (?:of )?(?:the )?(.+)",
        r"(?:picture|photo|image|pic)s? (?:of )(?:the )?(.+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, value, re.I)
        if match:
            return clean_name(match.group(1))
    return None


def pick_best_name_match(products: list[ProductCandidate], name_query: str) -> ProductCandidate:
    query_lower = name_query.lower()

    def score(product: ProductCandidate) -> int:
        base = name_score(product.title, name_query)
        title_lower = product.title.lower()
        for token in ("plus", "pro", "play", "ultra", "max"):
            if token in query_lower:
                if token in title_lower:
                    base += 4
                elif token in {"plus", "pro", "play", "ultra"} and token in title_lower.replace("max", ""):
                    pass
        if "plus" in query_lower and "plus" not in title_lower:
            base -= 2
        if "pro" in query_lower and "pro" not in title_lower:
            base -= 2
        return base

    return max(products, key=score)


def extract_name_query(question: str) -> str | None:
    value = question.strip()

    picture_match = re.search(
        r"(?:picture|photo|image|pic)\s+(?:of\s+)?(?:the\s+)?(.+)",
        value,
        re.I,
    )
    if picture_match:
        return clean_name(picture_match.group(1))

    match = re.search(r"(?:about|more about|know more about|information about)\s+(?:the\s+)?(.+)", value, re.I)
    if match:
        return clean_name(match.group(1))

    product_match = re.search(
        r"\b(?:doogee\s+)?((?:v\s*max(?:\s*(?:plus|pro|play|lr|2))?|blade\d+\s*(?:pro|max|ultra|turbo|play|energy)?|s\d+\s*(?:ultra|plus|pro|gt|x)?|v\d+\s*pro|fire|tab)[a-z0-9+\s-]*)",
        value,
        re.I,
    )
    if product_match and not re.search(r"\b(phones|under|below|less|cheaper|battery|price|recommend|compare|best|biggest)\b", value, re.I):
        return clean_name(product_match.group(0))

    return None


def resolve_context_handles(
    question: str,
    context_products: list[dict[str, Any]] | None,
) -> list[str]:
    if refers_to_previous_products(question.lower()) and context_products:
        handle = str(context_products[0].get("source_id") or context_products[0].get("handle") or "")
        return [handle] if handle else []
    return []


def extract_product_names_from_text(text: str) -> list[str]:
    patterns = [
        r"(?:DOOGEE|Doogee)\s+V\s*Max\s*Plus",
        r"(?:DOOGEE|Doogee)\s+V\s*Max\s*Pro",
        r"(?:DOOGEE|Doogee)\s+V\s*Max\s*Play",
        r"(?:DOOGEE|Doogee)\s+V\s*Max(?:\s*2|\s*LR)?",
        r"(?:DOOGEE|Doogee)\s+Blade\d+\s*(?:Pro|Max|Ultra|Turbo|Play|Energy)?",
        r"(?:DOOGEE|Doogee)\s+S\d+\s*(?:Ultra|Plus|Pro|GT|X|Cyber)?",
        r"(?:DOOGEE|Doogee)\s+Fire\s*\d*\s*(?:Power|Pro|Plus)?",
        r"(?:DOOGEE|Doogee)\s+Tab\s*[A-Za-z0-9\s+-]+",
        r"\bV\s*Max\s*Plus\b",
        r"\bV\s*Max\s*Pro\b",
        r"\bBlade\d+\s*(?:Pro|Max)\b",
    ]
    names: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            name = clean_name(match.group(0))
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            names.append(name)

    for chunk in re.split(r",|\band\b", text, flags=re.I):
        match = re.search(
            r"(?:DOOGEE|Doogee)\s+[A-Z][A-Za-z0-9\s+-]{2,48}",
            chunk,
            re.I,
        )
        if not match:
            continue
        name = clean_name(match.group(0))
        key = name.lower()
        if key in seen or len(name.split()) < 2:
            continue
        seen.add(key)
        names.append(name)
    return names


def names_from_history(history: list[dict[str, Any]] | None) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for turn in reversed(history or []):
        for name in extract_product_names_from_text(str(turn.get("content") or "")):
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            names.append(name)
    return names


def is_generic_picture_subject(name: str) -> bool:
    value = name.lower().strip()
    value = re.sub(r"^(?:\d+|one|two|three|four|five|six|seven|eight|some|a few|few)\s+of\s+", "", value)
    value = re.sub(r"^doogee'?s?\s+", "", value)
    generic = {
        "doogee phones",
        "doogee phone",
        "doogee's phones",
        "doogee's phone",
        "doogee's smartphone",
        "doogee's smartphones",
        "doogees phones",
        "phones",
        "phone",
        "smartphone",
        "smartphones",
        "products",
        "models",
        "devices",
        "rugged phones",
        "rugged phone",
    }
    if value in generic:
        return True
    if re.search(r"\b(smartphones?|phones?|products|models|devices|rugged)\b", value):
        return not bool(re.search(r"\b(v\s*max|blade|fire|tab|s\d+)\b", value))
    return value.endswith(" phones") or value.endswith(" phone") or value.endswith(" smartphones")


def extract_picture_count(question: str, default: int = 3) -> int:
    value = question.lower()
    digit_match = re.search(r"\b(\d+)\b", value)
    if digit_match:
        return max(1, min(8, int(digit_match.group(1))))
    word_counts = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
    }
    for word, count in word_counts.items():
        if re.search(rf"\b{word}\b", value):
            return count
    if "a few" in value or "some" in value:
        return 3
    return default


def normalize_customer_question(question: str) -> str:
    value = question.strip()
    value = re.sub(r"^(?:please\s+)?(?:can|could|would)\s+(?:you|u|i)\s+", "", value, flags=re.I)
    value = re.sub(r"^(?:please\s+)", "", value, flags=re.I)
    return value.strip()


def extract_link_subject(question: str) -> str | None:
    value = normalize_customer_question(question)
    patterns = [
        r"\b(?:send|give|share|show)\s+(?:me\s+)?(?:the\s+)?(?:link|url)\s+(?:to|for)\s+(?:the\s+)?(.+)",
        r"\b(?:link|url)\s+(?:to|for)\s+(?:the\s+)?(.+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, value, re.I)
        if match:
            return clean_name(match.group(1))
    return None


def is_link_request(question: str) -> bool:
    value = normalize_customer_question(question).lower()
    link_terms = (
        "link",
        "url",
        "product page",
        "store page",
        "official page",
        "produktseite",
        "shop-seite",
        "shopseite",
        "offizielle seite",
        "page produit",
        "page du produit",
        "boutique",
        "lien",
        "page officielle",
        "链接",
        "网址",
        "页面",
        "官网",
    )
    if not any(term in value for term in link_terms):
        return False
    if extract_link_subject(question) or extract_name_query(question):
        return True
    return refers_to_previous_products(value)


def is_picture_request(question: str) -> bool:
    value = normalize_customer_question(question).lower()
    if re.search(r"(图片|照片|相片)", question):
        return True
    if "图" in question and re.search(r"(看|显示|发|给|展示|要)", question):
        return True
    if re.search(r"\b(bilder?|fotos?)\b", value):
        return True
    if re.search(r"\bbild\b", value) and re.search(r"\b(zeig|zeigen|schick|send|sehen|anzeigen)\b", value):
        return True
    if re.search(r"\b(photos?|images?)\b", value) and re.search(
        r"\b(montre|montrer|envoie|envoyer|voir|affiche|afficher)\b", value
    ):
        return True
    if re.search(r"\bimage\b", value) and re.search(r"\b(du|de la|des|d'un|dune)\b", value):
        return True
    if re.search(r"\b(pictures?|photos?|pics?)\b", value):
        return True
    if re.search(r"\bimages?\b", value) and re.search(
        r"\b(show|see|look at|send|display|picture|photo|pic|give|get|view)\b", value
    ):
        return True
    if re.search(r"show me (?:the |a |an )?(?:picture|photo|image|pic)s?", value):
        return True
    if re.search(r"\b(?:give|get|view)\s+(?:me\s+)?(?:the |a |an )?(?:picture|photo|image|pic)s?", value):
        return True
    return False


def is_availability_request(question: str) -> bool:
    value = question.lower()
    chinese_terms = ("有货", "在售", "库存", "能买", "可以买", "售罄", "缺货")
    german_terms = (
        "verfügbar",
        "verfugbar",
        "lieferbar",
        "auf lager",
        "ausverkauft",
        "kaufen",
        "bestellen",
        "vorrätig",
        "vorratig",
    )
    french_terms = (
        "disponible",
        "en stock",
        "rupture",
        "acheter",
        "commander",
        "épuisé",
        "epuise",
    )
    if any(term in question for term in chinese_terms):
        return True
    if any(term in value for term in german_terms):
        return True
    if any(term in value for term in french_terms):
        return True
    return any(
        phrase in value
        for phrase in (
            "available",
            "availability",
            "in stock",
            "still buy",
            "buy it",
            "buy one",
            "purchase",
            "sold out",
            "can i get",
            "can i buy",
        )
    )


def is_conversational_product_question(question: str) -> bool:
    value = question.lower()
    return (
        is_picture_request(value)
        or is_availability_request(value)
        or refers_to_previous_products(value)
    )


def has_structured_filters(filters: ProductFilters) -> bool:
    return any(
        (
            filters.min_battery_mah is not None,
            filters.max_price is not None,
            filters.min_storage_gb is not None,
            filters.needs_night_vision,
            filters.released_since is not None,
        )
    )


def normalize_availability(value: str) -> str:
    return (value or "").strip().lower().replace("-", "_")


def short_product_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def clean_name(value: str) -> str:
    return re.sub(r"[?.!,]+$", "", value).strip()


def name_score(title: str, query: str) -> int:
    title_words = set(re.findall(r"[a-z0-9]+", title.lower()))
    query_words = set(re.findall(r"[a-z0-9]+", query.lower()))
    query_words.discard("doogee")
    if not query_words:
        return 0
    if " ".join(query_words) in title.lower():
        return len(query_words) + 3
    return len(title_words.intersection(query_words))


def refers_to_previous_products(value: str) -> bool:
    return bool(
        re.search(
            r"\b(?:it|them|those|these|that one|any of them|this one|that phone|this phone|still)\b",
            value,
        )
    )


def normalize_date(value: str) -> str:
    if not value:
        return ""
    return value[:10]


def intro_message(filters: ProductFilters, count: int, lang: str = "en") -> str:
    constraints = filter_constraint_labels(filters, lang)
    joined = ", ".join(constraints) if constraints else t("request_fallback", lang)
    return t("product_intro", lang, count=count, constraints=joined)


def no_match_message(filters: ProductFilters, lang: str = "en") -> str:
    constraints = filter_constraint_labels(filters, lang, short=True)
    return t("product_no_match", lang, constraints=", ".join(constraints))


def filter_constraint_labels(filters: ProductFilters, lang: str = "en", short: bool = False) -> list[str]:
    constraints: list[str] = []
    if filters.min_battery_mah is not None:
        if lang == "zh":
            constraints.append(f"电池至少 {filters.min_battery_mah}mAh")
        elif lang == "de":
            constraints.append(f"Akku mindestens {filters.min_battery_mah} mAh")
        elif lang == "fr":
            constraints.append(f"batterie d'au moins {filters.min_battery_mah} mAh")
        else:
            label = f"battery >= {filters.min_battery_mah}mAh" if short else f"battery at least {filters.min_battery_mah}mAh"
            constraints.append(label)
    if filters.max_price is not None:
        if lang == "zh":
            constraints.append(f"价格低于 ${filters.max_price:g}")
        elif lang == "de":
            constraints.append(f"Preis unter ${filters.max_price:g}")
        elif lang == "fr":
            constraints.append(f"prix inférieur à ${filters.max_price:g}")
        else:
            label = f"price < ${filters.max_price:g}" if short else f"price below ${filters.max_price:g}"
            constraints.append(label)
    if filters.min_storage_gb is not None:
        if lang == "zh":
            constraints.append(f"存储至少 {filters.min_storage_gb}GB")
        elif lang == "de":
            constraints.append(f"Speicher mindestens {filters.min_storage_gb} GB")
        elif lang == "fr":
            constraints.append(f"stockage d'au moins {filters.min_storage_gb} Go")
        else:
            constraints.append(f"storage at least {filters.min_storage_gb}GB")
    if filters.needs_night_vision:
        if lang == "zh":
            constraints.append("夜视")
        elif lang == "de":
            constraints.append("Nachtsicht")
        elif lang == "fr":
            constraints.append("vision nocturne")
        else:
            constraints.append("night vision")
    if filters.released_since:
        if lang == "zh":
            constraints.append(f"发布/上市时间不早于 {filters.released_since}")
        elif lang == "de":
            constraints.append(f"Veröffentlicht/seit {filters.released_since}")
        elif lang == "fr":
            constraints.append(f"publié/sorti depuis {filters.released_since}")
        else:
            constraints.append(f"published/released since {filters.released_since}")
    if filters.name_query:
        if lang == "zh":
            constraints.append(f"名称包含 {filters.name_query}")
        elif lang == "de":
            constraints.append(f"Name enthält {filters.name_query}")
        elif lang == "fr":
            constraints.append(f"nom contenant {filters.name_query}")
        else:
            constraints.append(f"name matching {filters.name_query}")
    if filters.context_handles:
        if lang == "zh":
            constraints.append("我们刚才讨论的产品")
        elif lang == "de":
            constraints.append("zu den besprochenen Produkten")
        elif lang == "fr":
            constraints.append("parmi les produits dont nous parlions")
        else:
            constraints.append("within the products we were discussing")
    return constraints


def candidate_to_source(product: ProductCandidate) -> dict[str, Any]:
    return {
        "title": product.title,
        "type": "product",
        "url": product.url,
        "score": 1.0,
        "tags": product.tags[:10],
        "images": product.images[:5],
    }


def candidate_to_product(product: ProductCandidate) -> dict[str, Any]:
    return {
        "source_id": product.handle,
        "handle": product.handle,
        "title": product.title,
        "url": product.url,
        "image": product.images[0] if product.images else "",
        "tags": product.tags[:6],
        "price": product.price,
        "battery_mah": product.battery_mah,
        "availability": product.availability,
        "published_at": product.published_at,
    }


def unique_images(products: list[ProductCandidate]) -> list[str]:
    seen: set[str] = set()
    images: list[str] = []
    for product in products:
        for image in product.images:
            if image in seen:
                continue
            seen.add(image)
            images.append(image)
    return images[:8]
