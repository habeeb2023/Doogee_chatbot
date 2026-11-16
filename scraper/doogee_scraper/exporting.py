"""CSV export for web search results and keyword alerts, using one shared column layout.

Both exports use the same columns (``origin`` says where a row came from), so files from
different exports can be pasted into one sheet and filtered together.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timezone
from typing import Any, Iterable

COLUMNS = [
    "origin",     # "search" or "alert"
    "keyword",
    "type",       # "news" or "video"
    "title",
    "source",     # news outlet or YouTube channel
    "url",
    "published",  # as shown by the source, e.g. "2026-11-16" or "3w ago"
    "date",       # ISO date; approximate for videos (YouTube only gives relative ages)
    "views",
    "duration",
    "match",      # how closely the title matches the keyword: exact, all, partial or none
    "relevance",  # 0-100 closeness score (higher = closer to the keyword)
    "found_at",   # when the search ran / when the alert first saw the item (UTC)
    "status",     # alerts only: "new", "read" or "baseline" (already existed when the alert was created)
    "rating",     # reviews only: star rating (0-5) when the title states one
]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def sanitize_cell(value: Any) -> str:
    """Make a value safe for spreadsheets: strip control characters and defuse formulas.

    Titles come from the open web, so a title like ``=HYPERLINK(...)`` must not be executed
    when the file is opened in Excel or Sheets.
    """
    text = _CONTROL_CHARS.sub("", "" if value is None else str(value))
    if text.startswith(_FORMULA_PREFIXES):
        text = "'" + text
    return text


def rows_to_csv(rows: Iterable[dict[str, Any]]) -> bytes:
    """UTF-8 with a BOM (so Excel reads non-ASCII text correctly) and CRLF line endings."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([sanitize_cell(row.get(column, "")) for column in COLUMNS])
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")


def search_rows(
    query: str,
    news: Iterable[dict[str, Any]],
    videos: Iterable[dict[str, Any]],
    found_at: str | None = None,
) -> list[dict[str, Any]]:
    found_at = found_at or _utc_now()
    rows: list[dict[str, Any]] = []
    for item in news or []:
        rows.append(
            {
                "origin": "search",
                "keyword": query,
                "type": "news",
                "title": item.get("title"),
                "source": item.get("source"),
                "url": item.get("url"),
                "published": item.get("published"),
                "date": item.get("date"),
                "match": item.get("match"),
                "relevance": item.get("score"),
                "found_at": found_at,
            }
        )
    for item in videos or []:
        rows.append(
            {
                "origin": "search",
                "keyword": query,
                "type": "video",
                "title": item.get("title"),
                "source": item.get("channel"),
                "url": item.get("url"),
                "published": item.get("published"),
                "date": item.get("date"),
                "views": item.get("views"),
                "duration": item.get("duration"),
                "match": item.get("match"),
                "relevance": item.get("score"),
                "found_at": found_at,
            }
        )
    return rows


def review_rows(query: str, reviews: Iterable[dict[str, Any]], found_at: str | None = None) -> list[dict[str, Any]]:
    found_at = found_at or _utc_now()
    return [
        {
            "origin": "reviews",
            "keyword": query,
            "type": "review",
            "title": item.get("title"),
            "source": item.get("source"),  # the review platform
            "url": item.get("url"),
            "published": item.get("published"),
            "date": item.get("date"),
            "match": item.get("match"),
            "relevance": item.get("score"),
            "found_at": found_at,
            "rating": item.get("rating"),
        }
        for item in reviews or []
    ]


def alert_rows(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in items:
        status = "baseline" if item.get("baseline") else ("read" if item.get("seen") else "new")
        rows.append(
            {
                "origin": "alert",
                "keyword": item.get("keyword"),
                "type": item.get("kind"),
                "title": item.get("title"),
                "source": item.get("source"),
                "url": item.get("url"),
                "published": item.get("published"),
                "duration": item.get("duration"),
                "match": item.get("match"),
                "relevance": item.get("score"),
                "found_at": item.get("found_at"),
                "status": status,
            }
        )
    return rows


def safe_filename(prefix: str, label: str = "", today: date | None = None) -> str:
    """e.g. ``doogee-search-doogee-v-max-2026-11-16.csv`` (ASCII only, no path characters)."""
    slug = re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")[:40]
    parts = [prefix] + ([slug] if slug else []) + [(today or date.today()).isoformat()]
    return "-".join(parts) + ".csv"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
