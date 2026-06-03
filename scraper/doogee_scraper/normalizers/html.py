from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.doogee_scraper.models import ImageRecord


NOISY_SELECTORS = (
    "script",
    "style",
    "noscript",
    "svg",
    "form",
    "[aria-hidden='true']",
)


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for selector in NOISY_SELECTORS:
        for node in soup.select(selector):
            node.decompose()
    text = soup.get_text(separator="\n")
    lines = [normalize_spaces(line) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def page_title(html: str, fallback: str = "") -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    if soup.title and soup.title.string:
        return normalize_spaces(soup.title.string)
    heading = soup.find(["h1", "h2"])
    if heading:
        return normalize_spaces(heading.get_text(" "))
    return fallback


def extract_images(html: str, base_url: str, image_type: str = "content") -> list[ImageRecord]:
    soup = BeautifulSoup(html or "", "html.parser")
    records: list[ImageRecord] = []
    seen: set[str] = set()
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-original")
        if not src:
            srcset = img.get("srcset") or ""
            src = srcset.split(",")[0].strip().split(" ")[0] if srcset else ""
        if not src:
            continue
        url = urljoin(base_url, src)
        if url in seen:
            continue
        seen.add(url)
        records.append(
            ImageRecord(
                url=url,
                alt_text=normalize_spaces(img.get("alt") or ""),
                image_type=image_type,
            )
        )
    return records


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def slug_from_url(url: str) -> str:
    slug = url.rstrip("/").split("/")[-1]
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", slug).strip("-").lower()
