from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ImageRecord:
    url: str
    alt_text: str = ""
    image_type: str = "unknown"


@dataclass
class ProductRecord:
    handle: str
    title: str
    source_url: str
    vendor: str = ""
    product_type: str = ""
    body_html: str = ""
    description: str = ""
    price: float | None = None
    compare_at_price: float | None = None
    currency: str = "USD"
    availability: str = "unknown"
    variants: list[dict[str, Any]] = field(default_factory=list)
    images: list[ImageRecord] = field(default_factory=list)
    collection_handles: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ArticleRecord:
    handle: str
    title: str
    source_url: str
    published_at: str = ""
    updated_at: str = ""
    author: str = ""
    content_html: str = ""
    content_text: str = ""
    images: list[ImageRecord] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class PageRecord:
    path: str
    title: str
    source_url: str
    content_html: str = ""
    content_text: str = ""
    images: list[ImageRecord] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class KnowledgeChunk:
    source_type: str
    source_id: str
    source_url: str
    title: str
    chunk_text: str
    chunk_index: int
    tags: list[str] = field(default_factory=list)
