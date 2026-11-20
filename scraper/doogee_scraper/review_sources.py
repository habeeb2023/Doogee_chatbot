"""Review text from official APIs: Google Places, Yelp Fusion and the Reddit API.

Each fetcher returns normalized review dicts (``title``, ``text``, ``rating``, ``author``, ``place``,
``date``, ``published``, ``url``, ``source``, ``platform``, ``kind``). They need keys from Settings;
the caller skips a source whose key is missing. Limits are the APIs' own: Google returns up to 5
reviews per place and Yelp 3 short excerpts per business.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import requests

TIMEOUT_SECONDS = 15
USER_AGENT = "DoogeeInsights/0.1 (local research tool)"
_LANGUAGE_CODES = {"en": "en", "zh": "zh-CN", "de": "de", "fr": "fr"}


class SourceError(RuntimeError):
    """A readable failure from one review source (bad key, quota, network...)."""


def _snippet(text: str, limit: int = 90) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _check(response: requests.Response, name: str) -> Any:
    if name == "Google Places" and response.status_code in (401, 403):
        raise SourceError(
            "Google refused your key (the key itself is fine, Google's side is blocking it). Check in Google Cloud Console: "
            "1) \"Places API (New)\" is enabled for the same project as the key (the older \"Places API\" does not work); "
            "2) billing is turned on for that project; "
            "3) under the key's API restrictions, \"Places API (New)\" is allowed (or restrictions are set to none); "
            "4) the key has no website/IP restriction that blocks this computer."
        )
    if response.status_code in (400, 401, 403):
        detail = ""
        try:
            body = response.json()
            error = body.get("error") if isinstance(body, dict) else None
            if isinstance(error, dict):
                detail = error.get("message") or error.get("description") or ""
            elif isinstance(error, str):
                detail = error
            elif isinstance(body, dict):
                detail = body.get("message") or ""
        except ValueError:
            pass
        raise SourceError(f"{name} rejected the request ({response.status_code}). {detail or 'Check the key in Settings.'}".strip())
    if response.status_code == 429:
        raise SourceError(f"{name} rate limit reached. Try again later.")
    try:
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        raise SourceError(f"{name} request failed: {exc}") from exc


# —— Google Places (New) ——
def google_reviews(query: str, api_key: str, language: str = "en", places: int = 5) -> list[dict[str, Any]]:
    response = requests.post(
        "https://places.googleapis.com/v1/places:searchText",
        headers={
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "places.id,places.displayName,places.rating,places.userRatingCount,places.googleMapsUri,places.reviews",
            "Content-Type": "application/json",
        },
        json={"textQuery": query, "languageCode": _LANGUAGE_CODES.get(language, "en"), "pageSize": max(1, min(places, 10))},
        timeout=TIMEOUT_SECONDS,
    )
    data = _check(response, "Google Places")
    results: list[dict[str, Any]] = []
    for place in data.get("places") or []:
        place_name = ((place.get("displayName") or {}).get("text")) or ""
        for review in place.get("reviews") or []:
            text = ((review.get("text") or {}).get("text")) or ((review.get("originalText") or {}).get("text")) or ""
            published = str(review.get("publishTime") or "")
            results.append(
                {
                    "title": place_name or _snippet(text),
                    "text": text.strip(),
                    "rating": review.get("rating"),
                    "author": ((review.get("authorAttribution") or {}).get("displayName")) or "",
                    "place": place_name,
                    "date": published[:10],
                    "published": review.get("relativePublishTimeDescription") or published[:10],
                    "url": review.get("googleMapsUri") or place.get("googleMapsUri") or "",
                    "source": "Google",
                    "platform": "google_api",
                    "kind": "review",
                }
            )
    return results


# —— Yelp Fusion ——
def yelp_reviews(query: str, api_key: str, location: str, businesses: int = 5) -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    search = _check(
        requests.get(
            "https://api.yelp.com/v3/businesses/search",
            headers=headers,
            params={"term": query, "location": location, "limit": max(1, min(businesses, 10))},
            timeout=TIMEOUT_SECONDS,
        ),
        "Yelp",
    )
    found = [b for b in search.get("businesses") or [] if b.get("id")]

    def one(business: dict[str, Any]) -> list[dict[str, Any]]:
        data = _check(
            requests.get(
                f"https://api.yelp.com/v3/businesses/{business['id']}/reviews",
                headers=headers,
                params={"limit": 3, "sort_by": "newest"},
                timeout=TIMEOUT_SECONDS,
            ),
            "Yelp",
        )
        out = []
        for review in data.get("reviews") or []:
            text = (review.get("text") or "").strip()
            created = str(review.get("time_created") or "")
            out.append(
                {
                    "title": business.get("name") or _snippet(text),
                    "text": text,
                    "rating": review.get("rating"),
                    "author": ((review.get("user") or {}).get("name")) or "",
                    "place": business.get("name") or "",
                    "date": created[:10],
                    "published": created[:10],
                    "url": review.get("url") or business.get("url") or "",
                    "source": "Yelp",
                    "platform": "yelp_api",
                    "kind": "review",
                }
            )
        return out

    results: list[dict[str, Any]] = []
    if not found:
        return results
    with ThreadPoolExecutor(max_workers=min(5, len(found))) as pool:
        for batch in pool.map(one, found):
            results.extend(batch)
    return results


# —— Reddit (app-only OAuth) ——
_token_cache: dict[tuple[str, str], tuple[str, float]] = {}


def _reddit_token(client_id: str, client_secret: str) -> str:
    cached = _token_cache.get((client_id, client_secret))
    if cached and cached[1] > time.time() + 30:
        return cached[0]
    response = requests.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    data = _check(response, "Reddit")
    token = data.get("access_token")
    if not token:
        raise SourceError(f"Reddit sign-in failed: {data.get('error') or 'no token returned'}. Check the client ID and secret.")
    _token_cache[(client_id, client_secret)] = (token, time.time() + float(data.get("expires_in") or 3600))
    return token


def reddit_posts(query: str, client_id: str, client_secret: str, limit: int = 25) -> list[dict[str, Any]]:
    token = _reddit_token(client_id, client_secret)
    response = requests.get(
        "https://oauth.reddit.com/search",
        headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT},
        params={"q": query, "limit": max(1, min(limit, 50)), "sort": "relevance", "type": "link", "raw_json": 1},
        timeout=TIMEOUT_SECONDS,
    )
    data = _check(response, "Reddit")
    results: list[dict[str, Any]] = []
    for child in (data.get("data") or {}).get("children") or []:
        post = child.get("data") or {}
        title = (post.get("title") or "").strip()
        if not title:
            continue
        created = post.get("created_utc")
        day = datetime.fromtimestamp(float(created), timezone.utc).date().isoformat() if created else ""
        subreddit = post.get("subreddit_name_prefixed") or ""
        results.append(
            {
                "title": title,
                "text": (post.get("selftext") or "").strip(),
                "rating": "",
                "author": post.get("author") or "",
                "place": subreddit,
                "date": day,
                "published": day,
                "url": "https://www.reddit.com" + (post.get("permalink") or ""),
                "source": "Reddit",
                "platform": "reddit_api",
                "kind": "review",
                "votes": post.get("score"),
            }
        )
    return results
