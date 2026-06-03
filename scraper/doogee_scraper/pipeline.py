from __future__ import annotations

from dataclasses import dataclass, field

from scraper.doogee_scraper.chunking import article_chunks, page_chunks, product_chunks
from scraper.doogee_scraper.embeddings.ollama import OllamaEmbedder
from scraper.doogee_scraper.http import HttpClient
from scraper.doogee_scraper.settings import (
    DEFAULT_COLLECTION_HANDLES,
    STATIC_PAGE_PATHS,
    ScraperSettings,
)
from scraper.doogee_scraper.sources.blog import fetch_blog_articles
from scraper.doogee_scraper.sources.pages import fetch_static_pages
from scraper.doogee_scraper.sources.shopify import (
    apply_collection_memberships,
    fetch_collection_members,
    fetch_products,
)
from scraper.doogee_scraper.storage import DoogeeDatabase


@dataclass
class ScrapeResult:
    counts: dict[str, int]
    errors: list[str] = field(default_factory=list)


class DoogeeScraperPipeline:
    def __init__(self, settings: ScraperSettings) -> None:
        self.settings = settings
        self.errors: list[str] = []

    def embed_existing_chunks(self) -> ScrapeResult:
        db = DoogeeDatabase(self.settings.db_path)
        db.setup()
        try:
            self._embed_chunks(db)
            counts = db.counts()
            db.insert_run_report(counts, self.errors)
            return ScrapeResult(counts=counts, errors=self.errors)
        finally:
            db.close()

    def run(self, include_embeddings: bool = False) -> ScrapeResult:
        client = HttpClient(
            user_agent=self.settings.user_agent,
            timeout_seconds=self.settings.timeout_seconds,
            delay_seconds=self.settings.request_delay_seconds,
            raw_dir=self.settings.raw_dir,
        )
        db = DoogeeDatabase(self.settings.db_path)
        db.setup()
        try:
            self._collect(client, db)
            if include_embeddings:
                self._embed_chunks(db)
            counts = db.counts()
            db.insert_run_report(counts, self.errors)
            return ScrapeResult(counts=counts, errors=self.errors)
        finally:
            db.close()

    def _collect(self, client: HttpClient, db: DoogeeDatabase) -> None:
        try:
            client.get_text(f"{self.settings.base_url}/robots.txt", raw_name="robots.txt")
        except Exception as exc:
            self.errors.append(f"robots.txt: {exc}")

        products = self._safe("products", lambda: fetch_products(self.settings, client), [])
        memberships = self._safe(
            "collections",
            lambda: fetch_collection_members(self.settings, client, DEFAULT_COLLECTION_HANDLES),
            {},
        )
        products = apply_collection_memberships(products, memberships)
        for product in products:
            if not product.handle:
                continue
            db.upsert_product(product)
            db.replace_chunks(product_chunks(product))

        articles = self._safe("blog articles", lambda: fetch_blog_articles(self.settings, client), [])
        for article in articles:
            if not article.handle:
                continue
            db.upsert_article(article)
            db.replace_chunks(article_chunks(article))

        pages, page_errors = fetch_static_pages(self.settings, client, STATIC_PAGE_PATHS)
        self.errors.extend(page_errors)
        for page in pages:
            db.upsert_page(page)
            db.replace_chunks(page_chunks(page))

    def _embed_chunks(self, db: DoogeeDatabase) -> None:
        embedder = OllamaEmbedder(
            base_url=self.settings.ollama_url,
            model=self.settings.embedding_model,
        )
        pending_chunks = list(db.iter_chunks_without_embeddings(self.settings.embedding_model))
        for row in pending_chunks:
            try:
                vector = embedder.embed(row["chunk_text"])
            except Exception as exc:
                self.errors.append(f"embedding chunk {row['id']}: {exc}")
                break
            db.upsert_embedding(row["id"], self.settings.embedding_model, vector)

    def _safe(self, label: str, fn, default):
        try:
            return fn()
        except Exception as exc:
            self.errors.append(f"{label}: {exc}")
            return default
