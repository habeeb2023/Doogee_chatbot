"""Keyless review finder: review pages from the popular review sites, for any keyword.

Trustpilot, Yelp, Amazon and friends block direct scraping and their official review APIs need
keys. Google News search, however, indexes pages from all of them and honours ``site:``, so each
platform is queried as ``<keyword> review site:<domain>``. Results are links to the review pages
(title, platform, date and, when the title states one, the star rating), not copied review text.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

from . import review_sources
from .relevance import annotate
from .sentiment import classify
from .websearch import _in_range, resolve_period, search_news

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
    keys: dict[str, str] | None = None,
    yelp_location: str = "United States",
) -> dict[str, Any]:
    """Collect reviews: API sources with review text (when keys are set) plus review-page links.

    One source failing does not fail the rest. Sources without a key are listed in ``setup``.
    """
    query = " ".join(query.split())[:200]
    limit = max(1, min(int(limit), 30))
    keys = keys or {}
    chosen = [key for key in (platforms or list(PLATFORMS)) if key in PLATFORMS] or list(PLATFORMS)
    start, end = resolve_period(period, date_from, date_to)

    # API sources that return real review text. Each needs its key(s) from Settings.
    api_jobs: dict[str, Any] = {}
    setup: list[str] = []

    def plan(label: str, ready: bool, job) -> None:
        (api_jobs.__setitem__(label, job) if ready else setup.append(label))

    plan("Google", bool(keys.get("google_places")), lambda: review_sources.google_reviews(query, keys["google_places"], language))
    plan("Yelp", bool(keys.get("yelp")), lambda: review_sources.yelp_reviews(query, keys["yelp"], yelp_location))
    plan(
        "Reddit",
        bool(keys.get("reddit_client_id") and keys.get("reddit_client_secret")),
        lambda: review_sources.reddit_posts(query, keys["reddit_client_id"], keys["reddit_client_secret"]),
    )

    def run_api(label: str) -> tuple[str, list[dict[str, Any]], str]:
        try:
            found = [item for item in api_jobs[label]() if _in_range(_parse_day(item.get("date")), start, end)]
            return label, found, ""
        except Exception as exc:  # bad key, quota, network... reported per source
            return label, [], str(exc)

    def run_pages(key: str) -> tuple[str, list[dict[str, Any]], str]:
        label, domain = PLATFORMS[key]
        try:
            found = search_news(f"{query} review site:{domain}", language, limit, start, end)
        except Exception as exc:
            return label, [], str(exc)
        for item in found:
            item.update(platform=key, source=label, kind="page", text="", author="", place="")
            rating = parse_rating(item["title"])
            item["rating"] = rating if rating is not None else ""
        return label, found, ""

    workers = max(1, len(chosen) + len(api_jobs))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        api_futures = [pool.submit(run_api, label) for label in api_jobs]
        page_futures = [pool.submit(run_pages, key) for key in chosen]
        api_outcomes = [future.result() for future in api_futures]
        page_outcomes = [future.result() for future in page_futures]

    # A source that returned real review text replaces its link-only twin, so nothing is listed twice.
    # If the API failed or found nothing, the links stay as a fallback.
    with_text = {label for label, found, _ in api_outcomes if found}
    reviews: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for label, found, error in api_outcomes:
        reviews.extend(found)
        if error:
            errors[label] = error
    for label, found, error in page_outcomes:
        if label not in with_text:
            reviews.extend(found)
        if error and label not in errors:
            errors[label] = error
    annotate(query, reviews, "source")
    for item in reviews:
        item.update(classify(item.get("text") or item.get("title", ""), item.get("rating")))
    return {
        "query": query,
        "period": {
            "type": period if (start or end) else "any",
            "from": start.isoformat() if start else "",
            "to": end.isoformat() if end else "",
        },
        "platforms": sorted({item["source"] for item in reviews} | set(PLATFORMS[key][0] for key in chosen)),
        "reviews": reviews,
        "errors": errors,
        "setup": setup,
        "with_text": sum(1 for item in reviews if item.get("text")),
    }


def _parse_day(value: Any):
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None
