"""Keyless internet search: news links (Google News RSS) and YouTube videos.

Supports an optional time period so product mentions can be viewed on a timeline.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import requests

from .relevance import annotate

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
TIMEOUT_SECONDS = 12

# UI language -> (Google News hl, gl, ceid)
NEWS_LOCALES = {
    "en": ("en-US", "US", "US:en"),
    "zh": ("zh-CN", "CN", "CN:zh-Hans"),
    "de": ("de", "DE", "DE:de"),
    "fr": ("fr", "FR", "FR:fr"),
}

PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}

# YouTube "upload date" search filters (sp parameter), keyed by window size in days.
YOUTUBE_UPLOAD_FILTERS = [(1, "EgQIAhAB"), (7, "EgQIAxAB"), (30, "EgQIBBAB"), (365, "EgQIBRAB")]

# Days per unit for YouTube's relative upload times, e.g. "8h ago", "3w ago", "7mo ago", "2 years ago".
_RELATIVE_UNITS = {"s": 0, "m": 0, "h": 0, "d": 1, "w": 7, "mo": 30, "y": 365}
_RELATIVE_RE = re.compile(
    r"(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?|[smhdwy])\b\s*ago",
    re.IGNORECASE,
)


def resolve_period(
    period: str = "any",
    date_from: str | None = None,
    date_to: str | None = None,
    today: date | None = None,
) -> tuple[date | None, date | None]:
    """Turn a period choice into an inclusive (start, end) date range; None means unbounded."""
    today = today or date.today()
    if period in PERIOD_DAYS:
        return today - timedelta(days=PERIOD_DAYS[period]), today
    if period == "custom":
        start, end = _parse_iso(date_from), _parse_iso(date_to)
        if start and end and start > end:
            start, end = end, start
        return start, end
    return None, None


def web_search(
    query: str,
    language: str = "en",
    limit: int = 8,
    period: str = "any",
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Search news and YouTube in parallel. One side failing does not fail the other."""
    query = " ".join(query.split())[:200]
    limit = max(1, min(int(limit), 50))
    start, end = resolve_period(period, date_from, date_to)
    with ThreadPoolExecutor(max_workers=2) as pool:
        news_future = pool.submit(_safe, search_news, query, language, limit, start, end)
        video_future = pool.submit(_safe, search_youtube, query, language, limit, start, end)
        news, news_error = news_future.result()
        videos, video_error = video_future.result()
    # Score how closely each result's name matches the keyword (the UI ranks and filters on this).
    annotate(query, news, "source")
    annotate(query, videos, "channel")
    return {
        "query": query,
        "period": {
            "type": period if (start or end) else "any",
            "from": start.isoformat() if start else "",
            "to": end.isoformat() if end else "",
        },
        "news": news,
        "videos": videos,
        "errors": {key: value for key, value in {"news": news_error, "videos": video_error}.items() if value},
    }


def _safe(func, *args) -> tuple[list[dict[str, str]], str]:
    try:
        return func(*args), ""
    except Exception as exc:  # network, parse, proxy... surfaced to the UI per section
        return [], str(exc)


def search_news(
    query: str,
    language: str = "en",
    limit: int = 8,
    start: date | None = None,
    end: date | None = None,
) -> list[dict[str, str]]:
    hl, gl, ceid = NEWS_LOCALES.get(language, NEWS_LOCALES["en"])
    operators = ""
    if start:
        operators += f" after:{start.isoformat()}"
    if end:
        operators += f" before:{(end + timedelta(days=1)).isoformat()}"  # 'before' is exclusive
    url = f"https://news.google.com/rss/search?q={quote_plus(query + operators)}&hl={hl}&gl={gl}&ceid={ceid}"
    response = _get(url, headers={"User-Agent": USER_AGENT})
    root = ET.fromstring(response.content)
    results: list[dict[str, str]] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        source_node = item.find("source")
        source = (source_node.text or "").strip() if source_node is not None and source_node.text else ""
        if source.lower() == "youtube":
            continue  # videos have their own section
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].rstrip()
        published = _news_date(item.findtext("pubDate") or "")
        if not _in_range(published, start, end):
            continue
        results.append(
            {
                "title": title,
                "url": link,
                "source": source,
                "published": published.isoformat() if published else (item.findtext("pubDate") or "").strip(),
                "date": published.isoformat() if published else "",
            }
        )
        if len(results) >= limit:
            break
    return results


def search_youtube(
    query: str,
    language: str = "en",
    limit: int = 8,
    start: date | None = None,
    end: date | None = None,
) -> list[dict[str, str]]:
    # Always request English: relative upload times ("3 weeks ago") are parsed into dates below.
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}&hl=en"
    upload_filter = _youtube_upload_filter(start)
    if upload_filter:
        url += f"&sp={upload_filter}"
    response = _get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        cookies={"CONSENT": "YES+1", "SOCS": "CAI"},
    )
    match = re.search(r"ytInitialData\s*=\s*(\{.*?\});\s*</script>", response.text, re.DOTALL)
    if not match:
        raise ValueError("YouTube returned an unexpected page (no video data found).")
    data = json.loads(match.group(1))
    bounded = start is not None or end is not None
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for video in _extract_videos(data):
        video_id = video["id"]
        if video_id in seen:
            continue
        seen.add(video_id)
        approx = _relative_date(video["published"])
        if bounded and (approx is None or not _in_range(approx, start, end)):
            continue  # cannot confirm it falls inside the chosen period
        results.append(
            {
                "title": video["title"],
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "channel": video["channel"],
                "duration": video["duration"],
                "views": video["views"],
                "published": video["published"],
                "date": approx.isoformat() if approx else "",  # approximate: YouTube only gives relative times
                "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
            }
        )
        if len(results) >= limit:
            break
    return results


def _extract_videos(data: Any):
    """Yield normalized videos from either YouTube result layout.

    YouTube serves two page layouts at random: the classic ``videoRenderer`` and the newer
    ``lockupViewModel``. Both are handled so results do not intermittently come back empty.
    """
    for renderer in _find_key(data, "videoRenderer"):
        if isinstance(renderer, dict) and renderer.get("videoId"):
            yield {
                "id": renderer["videoId"],
                "title": _runs_text(renderer.get("title")),
                "channel": _runs_text(renderer.get("ownerText") or renderer.get("longBylineText")),
                "duration": _runs_text(renderer.get("lengthText")),
                "views": _runs_text(renderer.get("viewCountText")),
                "published": _runs_text(renderer.get("publishedTimeText")),
            }
    for lockup in _find_key(data, "lockupViewModel"):
        if not isinstance(lockup, dict) or lockup.get("contentType") != "LOCKUP_CONTENT_TYPE_VIDEO":
            continue
        video_id = lockup.get("contentId")
        if not video_id:
            continue
        meta = (lockup.get("metadata") or {}).get("lockupMetadataViewModel") or {}
        channel = views = published = ""
        rows = ((meta.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []
        for row in rows:
            for part in row.get("metadataParts") or []:
                stack = (part.get("avatarStack") or {}).get("avatarStackViewModel") or {}
                text = str((part.get("text") or {}).get("content") or "")
                if stack and not channel:
                    channel = str((stack.get("text") or {}).get("content") or "")
                elif _RELATIVE_RE.search(text):
                    published = text
                elif "view" in str(part.get("accessibilityLabel") or "").lower() and text:
                    views = f"{text} views"
        badge = next(iter(_find_key(lockup.get("contentImage"), "thumbnailBadgeViewModel")), None) or {}
        yield {
            "id": video_id,
            "title": str((meta.get("title") or {}).get("content") or ""),
            "channel": channel,
            "duration": str(badge.get("text") or ""),
            "views": views,
            "published": published,
        }


def _get(url: str, **kwargs: Any) -> requests.Response:
    """GET with one retry: both sources occasionally time out on the first attempt."""
    last_error: Exception | None = None
    for _ in range(2):
        try:
            response = requests.get(url, timeout=TIMEOUT_SECONDS, **kwargs)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
    raise last_error  # type: ignore[misc]


def _youtube_upload_filter(start: date | None) -> str:
    if start is None:
        return ""
    days_back = (date.today() - start).days
    for window, value in YOUTUBE_UPLOAD_FILTERS:
        if days_back <= window:
            return value
    return ""  # older than a year: no native filter, results are filtered by date afterwards


def _relative_date(text: str, today: date | None = None) -> date | None:
    """'3 weeks ago' / 'Streamed 2 years ago' -> approximate date."""
    match = _RELATIVE_RE.search(text or "")
    if not match:
        return None
    unit = match.group(2).lower()
    key = "mo" if unit.startswith("mo") else unit[0]  # "m" alone means minutes; months start with "mo"
    today = today or date.today()
    return today - timedelta(days=int(match.group(1)) * _RELATIVE_UNITS[key])


def _in_range(value: date | None, start: date | None, end: date | None) -> bool:
    if value is None:
        return start is None and end is None
    return (start is None or value >= start) and (end is None or value <= end)


def _news_date(value: str) -> date | None:
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError):
        return None


def _parse_iso(value: str | None) -> date | None:
    try:
        return datetime.strptime((value or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _find_key(node: Any, key: str):
    """Yield the value of every ``key`` found anywhere in a nested dict/list structure."""
    if isinstance(node, dict):
        if key in node:
            yield node[key]
        for value in node.values():
            yield from _find_key(value, key)
    elif isinstance(node, list):
        for value in node:
            yield from _find_key(value, key)


def _runs_text(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    if isinstance(node.get("simpleText"), str):
        return node["simpleText"].strip()
    runs = node.get("runs")
    if isinstance(runs, list):
        return "".join(str(run.get("text", "")) for run in runs if isinstance(run, dict)).strip()
    return ""
