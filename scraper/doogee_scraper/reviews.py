"""Keyless review finder: review pages from the popular review sites, for any keyword.

Trustpilot, Yelp, Amazon and friends block direct scraping and their official review APIs need
keys. Google News search, however, indexes pages from all of them and honours ``site:``, so each
platform is queried as ``<keyword> review site:<domain>``. Results are links to the review pages
(title, platform, date and, when the title states one, the star rating), not copied review text.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .relevance import annotate
from .websearch import resolve_period, search_news

# key -> (label shown in the UI, site: domain)
PLATFORMS: dict[str, tuple[str, str]] = {
    "trustpilot": ("Trustpilot", "trustpilot.com"),
    "yelp": ("Yelp", "yelp.com"),
    "google": ("Google Play", "play.google.com"),
    "amazon": ("Amazon", "amazon.com"),
    "reddit": ("Reddit", "reddit.com"),
    "bestbuy": ("Best Buy", "bestbuy.com"),
}

# '1.6 / 5', '4.5 out of 5', '4 stars', '4.5★'
_RATING_RES = (
    re.compile(r"(\d(?:[.,]\d)?)\s*/\s*5\b"),
    re.compile(r"(\d(?:[.,]\d)?)\s*(?:out of|von|sur)\s*5\b", re.IGNORECASE),
    re.compile(r"(\d(?:[.,]\d)?)\s*(?:stars?|sterne|étoiles?|星)", re.IGNORECASE),
    re.compile(r"(\d(?:[.,]\d)?)\s*[★⭐]"),
)


def parse_rating(title: str) -> float | None:
    """Star rating (0-5) stated in a review title, or None."""
    for pattern in _RATING_RES:
        match = pattern.search(title or "")
        if match:
            value = float(match.group(1).replace(",", "."))
            if 0 <= value <= 5:
                return value
    return None


def search_reviews(
    query: str,
    language: str = "en",
    limit: int = 10,
    period: str = "any",
    date_from: str | None = None,
    date_to: str | None = None,
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Look for reviews on every chosen platform in parallel; one failing does not fail the rest."""
    query = " ".join(query.split())[:200]
    limit = max(1, min(int(limit), 30))
    chosen = [key for key in (platforms or list(PLATFORMS)) if key in PLATFORMS] or list(PLATFORMS)
    start, end = resolve_period(period, date_from, date_to)

    def one(key: str) -> tuple[str, list[dict[str, Any]], str]:
        label, domain = PLATFORMS[key]
        try:
            found = search_news(f"{query} review site:{domain}", language, limit, start, end)
        except Exception as exc:  # network, parse, proxy... reported per platform
            return key, [], str(exc)
        for item in found:
            item["platform"] = key
            item["source"] = label  # the shared "Source" filter groups by this
            rating = parse_rating(item["title"])
            item["rating"] = rating if rating is not None else ""
        return key, found, ""

    with ThreadPoolExecutor(max_workers=len(chosen)) as pool:
        outcomes = list(pool.map(one, chosen))

    reviews: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for key, found, error in outcomes:
        reviews.extend(found)
        if error:
            errors[PLATFORMS[key][0]] = error
    annotate(query, reviews, "source")
    return {
        "query": query,
        "period": {
            "type": period if (start or end) else "any",
            "from": start.isoformat() if start else "",
            "to": end.isoformat() if end else "",
        },
        "platforms": [PLATFORMS[key][0] for key in chosen],
        "reviews": reviews,
        "errors": errors,
    }
