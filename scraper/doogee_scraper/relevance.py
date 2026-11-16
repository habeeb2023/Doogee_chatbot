"""How closely does a result's name match the keyword the user typed?

Search engines return anything remotely related. This scores each result by its *title*
(and, as a weaker signal, its source/channel) so the closest matches can be listed first:

    exact    the whole keyword appears as a phrase       "Doogee V Max Review"   for "doogee v max"
    all      every keyword word appears, in any order    "Max V by Doogee"       for "doogee v max"
    partial  only some of the words appear               "Doogee S200 review"    for "doogee v max"
    none     none of the words appear in the title

``exact`` and ``all`` count as *best matches*; the rest are "loosely related".
"""

from __future__ import annotations

import re
import unicodedata

BEST_MATCHES = ("exact", "all")


def normalize(text: str | None) -> str:
    """Case-, accent- and punctuation-insensitive form: "Über-Max!" -> "uber max"."""
    folded = unicodedata.normalize("NFKD", text or "").casefold()
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[\W_]+", " ", folded).split())


def _has_phrase(haystack: str, needle: str) -> int:
    """Index of ``needle`` in ``haystack`` as a whole-word phrase, or -1.

    Boundaries only apply to ASCII letters/digits, so "s200" does not match inside "s200x"
    (a different model) while Chinese text, which has no spaces, still matches.
    """
    match = re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", haystack)
    return match.start() if match else -1


def score_match(keyword: str, title: str, source: str = "") -> dict[str, int | str]:
    """Return ``{"match": "exact"|"all"|"partial"|"none", "score": 0-100}``."""
    needle = normalize(keyword)
    name = normalize(title)
    if not needle:
        return {"match": "none", "score": 0}

    words = needle.split()
    title_words = set(name.split())
    position = _has_phrase(name, needle)

    if position >= 0:
        # Closer = shorter title around the phrase, and the phrase nearer the start.
        length_ratio = min(1.0, len(needle) / max(len(name), 1))
        start_bonus = 1.0 - position / max(len(name), 1)
        return {"match": "exact", "score": round(70 + 20 * length_ratio + 10 * start_bonus)}

    matched = [word for word in words if word in title_words or _has_phrase(name, word) >= 0]
    if len(matched) == len(words):
        coverage = min(1.0, len(words) / max(len(name.split()), 1))
        return {"match": "all", "score": round(50 + 15 * coverage)}

    score = round(10 + 30 * len(matched) / len(words)) if matched else 0
    # A channel/outlet named after the keyword (e.g. the official "Doogee" channel) is a weaker hint.
    if _has_phrase(normalize(source), needle) >= 0:
        return {"match": "partial", "score": max(score, 40)}
    return {"match": "partial" if matched else "none", "score": score}


def is_best_match(match: str | None) -> bool:
    return match in BEST_MATCHES


def annotate(keyword: str, items: list[dict], source_key: str) -> None:
    """Add ``match`` and ``score`` to each search-result dict in place."""
    for item in items:
        item.update(score_match(keyword, item.get("title", ""), item.get(source_key, "")))
