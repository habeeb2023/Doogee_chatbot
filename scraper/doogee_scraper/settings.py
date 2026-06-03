from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScraperSettings:
    base_url: str = "https://www.doogee.com"
    user_agent: str = "DoogeeKnowledgeBot/0.1 (+local research scraper)"
    timeout_seconds: int = 30
    request_delay_seconds: float = 0.5
    product_page_limit: int = 250
    raw_dir: Path = Path("data/raw")
    db_path: Path = Path("data/doogee.sqlite")
    ollama_url: str = "http://localhost:11434"
    embedding_model: str = "nomic-embed-text"
    chat_model: str = "deepseek-r1"


DEFAULT_COLLECTION_HANDLES = (
    "all",
    "rugged-phones",
    "tablets",
    "smartphones",
    "smartwatches",
    "headphones",
    "speakers",
)


STATIC_PAGE_PATHS = (
    "/",
    "/pages/shipping-policy",
    "/pages/refund-policy",
    "/pages/privacy-policy",
    "/pages/terms-of-service",
    "/policies/shipping-policy",
    "/policies/refund-policy",
    "/policies/privacy-policy",
    "/policies/terms-of-service",
)
