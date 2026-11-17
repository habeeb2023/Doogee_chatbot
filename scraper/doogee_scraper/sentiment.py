"""Quick, offline sentiment and topic tagging for review text.

A star rating is the best signal, so it wins when present. Without one (Reddit posts, news
headlines) a small word list decides. It is deliberately simple and explainable; the LLM adds the
nuance when it writes the insights.
"""

from __future__ import annotations

import re
from typing import Any

from .relevance import normalize

POSITIVE = {
    "good", "great", "excellent", "amazing", "awesome", "love", "loved", "best", "perfect", "fantastic",
    "recommend", "recommended", "happy", "solid", "impressed", "impressive", "reliable", "worth", "smooth",
    "fast", "durable", "tough", "sturdy", "bright", "beautiful", "nice", "satisfied", "superb", "brilliant",
    "wonderful", "pleased", "gut", "sehr", "super", "genial", "bon", "excellent", "parfait", "bien",
}
NEGATIVE = {
    "bad", "poor", "terrible", "awful", "worst", "hate", "hated", "broke", "broken", "cheap", "slow", "laggy",
    "lag", "disappointed", "disappointing", "scam", "fake", "fraud", "refund", "return", "returned", "defective",
    "useless", "waste", "problem", "problems", "issue", "issues", "failed", "fails", "crash", "crashes", "dead",
    "overheating", "unreliable", "avoid", "regret", "garbage", "junk", "stopped", "bug", "bugs", "schlecht",
    "mauvais", "nul", "arnaque", "cassé",
}
NEGATIONS = {"not", "no", "never", "isnt", "isn", "wasnt", "dont", "doesnt", "didnt", "cant", "without", "nicht", "pas"}

TOPICS: dict[str, tuple[str, ...]] = {
    "Battery": ("battery", "charge", "charging", "mah", "autonomy", "akku", "batterie"),
    "Screen": ("screen", "display", "brightness", "refresh rate", "amoled", "bildschirm", "écran"),
    "Camera": ("camera", "photo", "photos", "video quality", "lens", "night vision", "kamera", "caméra"),
    "Performance": ("performance", "speed", "lag", "laggy", "processor", "ram", "fast", "slow", "gaming", "smooth"),
    "Durability": ("rugged", "durable", "drop", "waterproof", "ip68", "ip69", "tough", "sturdy", "shock", "dust"),
    "Price & value": ("price", "value", "cheap", "expensive", "worth", "money", "deal", "affordable", "preis"),
    "Software": ("software", "android", "update", "updates", "bloatware", "ui", "bug", "bugs", "os"),
    "Support & warranty": ("support", "warranty", "customer service", "refund", "return", "replacement", "garantie"),
    "Shipping": ("shipping", "delivery", "arrived", "package", "packaging", "delivered", "versand", "livraison"),
    "Connectivity": ("signal", "network", "5g", "4g", "wifi", "bluetooth", "gps", "nfc", "sim", "volte"),
    "Sound": ("speaker", "sound", "audio", "volume", "loud", "ton", "son"),
}


def rating_sentiment(rating: Any) -> str | None:
    try:
        value = float(rating)
    except (TypeError, ValueError):
        return None
    if value >= 4:
        return "positive"
    if value <= 2:
        return "negative"
    return "neutral"


def text_sentiment(text: str) -> str:
    words = normalize(text).split()
    score = 0
    for index, word in enumerate(words):
        sign = 1 if word in POSITIVE else -1 if word in NEGATIVE else 0
        if not sign:
            continue
        if any(prev in NEGATIONS for prev in words[max(0, index - 2) : index]):
            sign = -sign
        score += sign
    return "positive" if score >= 1 else "negative" if score <= -1 else "neutral"


def find_topics(text: str) -> list[str]:
    haystack = f" {normalize(text)} "
    return [
        topic
        for topic, needles in TOPICS.items()
        if any(re.search(r"(?<![a-z0-9])" + re.escape(normalize(needle)) + r"(?![a-z0-9])", haystack) for needle in needles)
    ]


def classify(text: str, rating: Any = None) -> dict[str, Any]:
    """``{"sentiment": positive|neutral|negative, "sentiment_basis": rating|text, "topics": [...]}``."""
    by_rating = rating_sentiment(rating)
    return {
        "sentiment": by_rating or text_sentiment(text),
        "sentiment_basis": "rating" if by_rating else "text",
        "topics": find_topics(text),
    }
