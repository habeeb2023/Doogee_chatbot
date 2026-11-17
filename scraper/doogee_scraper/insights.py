"""Numbers and LLM analysis behind the Insights tab.

``build_overview`` boils everything collected (web search, reviews, alerts) down to compact facts
and a few quotes, so a local model can see the *whole* picture within its context window.
``analyze`` asks the model for findings and suggestions, and falls back to plain rules when no
model is reachable so the report is never empty.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Any, Callable

LANGUAGE_NAMES = {"en": "English", "zh": "Simplified Chinese", "de": "German", "fr": "French"}
SENTIMENTS = ("positive", "neutral", "negative")
SCOPES = ("search", "reviews", "alerts", "report")


def _month(value: Any) -> str:
    text = str(value or "")
    return text[:7] if re.match(r"^\d{4}-\d{2}", text) else ""


def _source(item: dict[str, Any]) -> str:
    return str(item.get("channel") or item.get("source") or "Unknown")


def _top(counter: Counter, n: int = 8) -> list[dict[str, Any]]:
    return [{"name": name, "count": count} for name, count in counter.most_common(n)]


def _clip(text: str, limit: int = 260) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# —— per-dataset stats ——
def search_stats(search: dict[str, Any] | None) -> dict[str, Any] | None:
    news = [i for i in (search or {}).get("news") or [] if isinstance(i, dict)]
    videos = [i for i in (search or {}).get("videos") or [] if isinstance(i, dict)]
    if not news and not videos:
        return None
    items = news + videos
    months = Counter(m for m in (_month(i.get("date")) for i in items) if m)
    return {
        "total": len(items),
        "news": len(news),
        "videos": len(videos),
        "best_matches": sum(1 for i in items if i.get("match") in ("exact", "all")),
        "top_outlets": _top(Counter(_source(i) for i in news)),
        "top_channels": _top(Counter(_source(i) for i in videos)),
        "by_month": dict(sorted(months.items())),
        "undated": sum(1 for i in items if not i.get("date")),
        "sample_titles": [_clip(i.get("title"), 120) for i in sorted(items, key=lambda i: -(i.get("score") or 0))[:6]],
    }


def review_stats(reviews: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    items = [i for i in reviews or [] if isinstance(i, dict)]
    if not items:
        return None
    sentiment = Counter(i.get("sentiment") or "neutral" for i in items)
    ratings = [float(i["rating"]) for i in items if str(i.get("rating", "")).replace(".", "", 1).isdigit()]
    by_source: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "positive": 0, "neutral": 0, "negative": 0, "ratings": []})
    by_month: dict[str, Counter] = defaultdict(Counter)
    topics: dict[str, Counter] = defaultdict(Counter)
    for item in items:
        sent = item.get("sentiment") or "neutral"
        row = by_source[_source(item)]
        row["count"] += 1
        row[sent] += 1
        if str(item.get("rating", "")).replace(".", "", 1).isdigit():
            row["ratings"].append(float(item["rating"]))
        if _month(item.get("date")):
            by_month[_month(item.get("date"))][sent] += 1
        for topic in item.get("topics") or []:
            topics[topic]["count"] += 1
            topics[topic][sent] += 1

    def quotes(kind: str) -> list[dict[str, str]]:
        pool = [i for i in items if i.get("sentiment") == kind and (i.get("text") or i.get("title"))]
        pool.sort(key=lambda i: (not i.get("text"), -len(i.get("text") or "")))
        return [{"site": _source(i), "text": _clip(i.get("text") or i.get("title"))} for i in pool[:5]]

    return {
        "total": len(items),
        "with_text": sum(1 for i in items if i.get("text")),
        "sentiment": {name: sentiment.get(name, 0) for name in SENTIMENTS},
        "sentiment_percent": {name: round(100 * sentiment.get(name, 0) / len(items)) for name in SENTIMENTS},
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "rated": len(ratings),
        "by_site": [
            {
                "name": name,
                "count": row["count"],
                "positive": row["positive"],
                "neutral": row["neutral"],
                "negative": row["negative"],
                "average_rating": round(sum(row["ratings"]) / len(row["ratings"]), 2) if row["ratings"] else None,
            }
            for name, row in sorted(by_source.items(), key=lambda kv: -kv[1]["count"])[:8]
        ],
        "by_month": {m: {s: c.get(s, 0) for s in SENTIMENTS} for m, c in sorted(by_month.items())},
        "topics": [
            {"topic": name, **{k: c.get(k, 0) for k in ("count",) + SENTIMENTS}}
            for name, c in sorted(topics.items(), key=lambda kv: -kv[1]["count"])[:10]
        ],
        "quotes": {"negative": quotes("negative"), "positive": quotes("positive")},
    }


def alert_stats(items: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    rows = [i for i in items or [] if isinstance(i, dict)]
    if not rows:
        return None
    months = Counter(m for m in (_month(i.get("found_at")) for i in rows) if m)
    return {
        "total": len(rows),
        "unread": sum(1 for i in rows if not i.get("seen")),
        "by_keyword": _top(Counter(str(i.get("keyword") or "?") for i in rows)),
        "by_kind": dict(Counter(str(i.get("kind") or "?") for i in rows)),
        "top_sources": _top(Counter(_source(i) for i in rows)),
        "by_month": dict(sorted(months.items())),
    }


def build_overview(
    query: str,
    search: dict[str, Any] | None = None,
    reviews: list[dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    overview: dict[str, Any] = {"keyword": query}
    for name, value in (("web_search", search_stats(search)), ("reviews", review_stats(reviews)), ("alerts", alert_stats(alerts))):
        if value:
            overview[name] = value
    return overview


# —— LLM ——
_SCOPE_FOCUS = {
    "search": (
        "web search coverage (news articles and YouTube videos). Comment on volume, the news vs video split, "
        "which outlets and channels dominate, the trend over time and how closely results match the keyword."
    ),
    "reviews": (
        "customer reviews. Comment on overall sentiment and ratings, differences between sites, which topics "
        "drive praise and complaints, and what the quotes show."
    ),
    "alerts": "keyword alerts: how much new content appeared, for which keywords, from which sources and when.",
    "report": (
        "ALL the data together (web search coverage, reviews, alerts). Give an executive overview: how the brand "
        "is perceived, where coverage and sentiment agree or conflict, and the most important next steps."
    ),
}


def _prompts(scope: str, language: str, overview: dict[str, Any]) -> tuple[str, str]:
    answer_language = LANGUAGE_NAMES.get(language, "English")
    system = (
        "You are a careful data analyst for a consumer-electronics brand (Doogee rugged phones). "
        "You only use the numbers, percentages and quotes you are given (never recompute or invent figures). "
        f"Write all text in {answer_language}. Reply with a single JSON object and nothing else."
    )
    data = json.dumps(overview, ensure_ascii=False, separators=(",", ":"))
    if len(data) > 9000:  # stay inside a small model's context window
        data = data[:9000] + "…(truncated)"
    user = (
        f"Analyse the data below, focusing on {_SCOPE_FOCUS[scope]}\n\n"
        f"DATA (JSON):\n{data}\n\n"
        'Return JSON with exactly these keys: {"summary": "2-4 sentences", "highlights": ["3-5 short findings with numbers"], '
        '"concerns": ["0-4 risks or problems, empty list if none"], '
        '"suggestions": ["3-6 concrete, actionable ways to act on or dig further into this data"]}.'
    )
    return system, user


def parse_analysis(raw: str) -> dict[str, Any]:
    """Pull the JSON object out of a model reply; a plain-text reply becomes the summary."""
    text = (raw or "").strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    parsed: Any = None
    if match:
        try:
            parsed = json.loads(match.group(0))
        except ValueError:
            parsed = None
    if not isinstance(parsed, dict):
        return {"summary": text[:1200], "highlights": [], "concerns": [], "suggestions": []}

    def strings(value: Any) -> list[str]:
        if isinstance(value, str):
            value = [value]
        return [str(v).strip() for v in value if str(v).strip()][:8] if isinstance(value, list) else []

    return {
        "summary": str(parsed.get("summary") or "").strip(),
        "highlights": strings(parsed.get("highlights")),
        "concerns": strings(parsed.get("concerns")),
        "suggestions": strings(parsed.get("suggestions")),
    }


def rule_based(overview: dict[str, Any]) -> dict[str, Any]:
    """Plain-rules findings, used when no LLM is available."""
    highlights: list[str] = []
    concerns: list[str] = []
    suggestions: list[str] = []
    search = overview.get("web_search")
    if search:
        highlights.append(f"{search['total']} web results: {search['news']} news articles and {search['videos']} videos.")
        if search["top_outlets"]:
            top = search["top_outlets"][0]
            highlights.append(f"Most coverage comes from {top['name']} ({top['count']} articles).")
        suggestions.append("Narrow the period or add a model name to the keyword to separate current from older coverage.")
    reviews = overview.get("reviews")
    if reviews:
        s = reviews["sentiment"]
        total = max(reviews["total"], 1)
        highlights.append(f"{s['positive']} positive, {s['neutral']} neutral and {s['negative']} negative of {reviews['total']} reviews.")
        if reviews["average_rating"] is not None:
            highlights.append(f"Average star rating {reviews['average_rating']} across {reviews['rated']} rated reviews.")
        if s["negative"] / total >= 0.3:
            concerns.append(f"{round(100 * s['negative'] / total)}% of reviews are negative.")
        worst = max(reviews["topics"], key=lambda t: t["negative"], default=None)
        if worst and worst["negative"]:
            concerns.append(f"{worst['topic']} has the most negative mentions ({worst['negative']}).")
            suggestions.append(f"Look into {worst['topic'].lower()} complaints first and reply to the affected reviewers.")
        suggestions.append("Add review API keys in Settings to pull more review text for a fuller picture.")
    alerts = overview.get("alerts")
    if alerts:
        highlights.append(f"{alerts['total']} alert items, {alerts['unread']} unread.")
    return {
        "summary": "AI analysis was unavailable, so these findings come from simple rules over the data.",
        "highlights": highlights,
        "concerns": concerns,
        "suggestions": suggestions,
    }


def analyze(
    scope: str,
    language: str,
    overview: dict[str, Any],
    ask: Callable[[str, str], str],
) -> dict[str, Any]:
    """Run the analysis through ``ask(system, user) -> reply``; never raises."""
    scope = scope if scope in SCOPES else "report"
    if len(overview) <= 1:  # only the keyword: nothing to analyse
        return {"source": "none", "summary": "", "highlights": [], "concerns": [], "suggestions": [], "error": "No data to analyse yet."}
    system, user = _prompts(scope, language, overview)
    try:
        result = parse_analysis(ask(system, user))
        if not (result["summary"] or result["highlights"]):
            raise ValueError("The model returned an empty answer.")
        return {"source": "llm", **result, "error": ""}
    except Exception as exc:
        return {"source": "rules", **rule_based(overview), "error": str(exc)}
