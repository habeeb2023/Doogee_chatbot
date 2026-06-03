from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from scraper.doogee_scraper.models import ArticleRecord, KnowledgeChunk, PageRecord, ProductRecord


class DoogeeDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=30)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")

    def close(self) -> None:
        self.connection.close()

    def setup(self) -> None:
        self.connection.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS products (
                handle TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_url TEXT NOT NULL,
                vendor TEXT,
                product_type TEXT,
                description TEXT,
                price REAL,
                compare_at_price REAL,
                currency TEXT,
                availability TEXT,
                variants_json TEXT,
                raw_json TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS articles (
                handle TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_url TEXT NOT NULL,
                published_at TEXT,
                updated_at TEXT,
                author TEXT,
                content_text TEXT,
                content_html TEXT,
                scraped_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS pages (
                path TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_url TEXT NOT NULL,
                content_text TEXT,
                content_html TEXT,
                scraped_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                url TEXT NOT NULL,
                alt_text TEXT,
                image_type TEXT,
                UNIQUE(source_type, source_id, url)
            );

            CREATE TABLE IF NOT EXISTS tags (
                source_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                tag TEXT NOT NULL,
                UNIQUE(source_type, source_id, tag)
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                source_url TEXT NOT NULL,
                title TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                chunk_text TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                UNIQUE(source_type, source_id, chunk_index)
            );

            CREATE TABLE IF NOT EXISTS embeddings (
                chunk_id INTEGER PRIMARY KEY,
                model TEXT NOT NULL,
                vector_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(chunk_id) REFERENCES chunks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS scrape_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT DEFAULT CURRENT_TIMESTAMP,
                products_count INTEGER DEFAULT 0,
                articles_count INTEGER DEFAULT 0,
                pages_count INTEGER DEFAULT 0,
                chunks_count INTEGER DEFAULT 0,
                embeddings_count INTEGER DEFAULT 0,
                errors_json TEXT DEFAULT '[]'
            );
            """
        )
        self.connection.commit()

    def upsert_product(self, product: ProductRecord) -> None:
        self.connection.execute(
            """
            INSERT INTO products (
                handle, title, source_url, vendor, product_type, description,
                price, compare_at_price, currency, availability, variants_json, raw_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(handle) DO UPDATE SET
                title=excluded.title,
                source_url=excluded.source_url,
                vendor=excluded.vendor,
                product_type=excluded.product_type,
                description=excluded.description,
                price=excluded.price,
                compare_at_price=excluded.compare_at_price,
                currency=excluded.currency,
                availability=excluded.availability,
                variants_json=excluded.variants_json,
                raw_json=excluded.raw_json,
                updated_at=CURRENT_TIMESTAMP
            """,
            (
                product.handle,
                product.title,
                product.source_url,
                product.vendor,
                product.product_type,
                product.description,
                product.price,
                product.compare_at_price,
                product.currency,
                product.availability,
                json.dumps(product.variants, ensure_ascii=False),
                json.dumps(product.raw, ensure_ascii=False),
            ),
        )
        self._replace_images("product", product.handle, product.images)
        self._replace_tags("product", product.handle, product.tags)
        self.connection.commit()

    def upsert_article(self, article: ArticleRecord) -> None:
        self.connection.execute(
            """
            INSERT INTO articles (
                handle, title, source_url, published_at, updated_at, author,
                content_text, content_html, scraped_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(handle) DO UPDATE SET
                title=excluded.title,
                source_url=excluded.source_url,
                published_at=excluded.published_at,
                updated_at=excluded.updated_at,
                author=excluded.author,
                content_text=excluded.content_text,
                content_html=excluded.content_html,
                scraped_at=CURRENT_TIMESTAMP
            """,
            (
                article.handle,
                article.title,
                article.source_url,
                article.published_at,
                article.updated_at,
                article.author,
                article.content_text,
                article.content_html,
            ),
        )
        self._replace_images("article", article.handle, article.images)
        self._replace_tags("article", article.handle, article.tags)
        self.connection.commit()

    def upsert_page(self, page: PageRecord) -> None:
        self.connection.execute(
            """
            INSERT INTO pages (path, title, source_url, content_text, content_html, scraped_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(path) DO UPDATE SET
                title=excluded.title,
                source_url=excluded.source_url,
                content_text=excluded.content_text,
                content_html=excluded.content_html,
                scraped_at=CURRENT_TIMESTAMP
            """,
            (page.path, page.title, page.source_url, page.content_text, page.content_html),
        )
        self._replace_images("page", page.path, page.images)
        self._replace_tags("page", page.path, page.tags)
        self.connection.commit()

    def replace_chunks(self, chunks: Iterable[KnowledgeChunk]) -> None:
        chunk_list = list(chunks)
        source_keys = {(chunk.source_type, chunk.source_id) for chunk in chunk_list}
        for source_type, source_id in source_keys:
            self.connection.execute(
                """
                DELETE FROM embeddings
                WHERE chunk_id IN (
                    SELECT id
                    FROM chunks
                    WHERE source_type = ? AND source_id = ?
                )
                """,
                (source_type, source_id),
            )
            self.connection.execute(
                "DELETE FROM chunks WHERE source_type = ? AND source_id = ?",
                (source_type, source_id),
            )
        for chunk in chunk_list:
            self.connection.execute(
                """
                INSERT INTO chunks (
                    source_type, source_id, source_url, title, chunk_index, chunk_text, tags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.source_type,
                    chunk.source_id,
                    chunk.source_url,
                    chunk.title,
                    chunk.chunk_index,
                    chunk.chunk_text,
                    json.dumps(chunk.tags, ensure_ascii=False),
                ),
            )
        self.connection.commit()

    def iter_chunks_without_embeddings(self, model: str) -> Iterable[sqlite3.Row]:
        return self.connection.execute(
            """
            SELECT chunks.*
            FROM chunks
            LEFT JOIN embeddings ON embeddings.chunk_id = chunks.id AND embeddings.model = ?
            WHERE embeddings.chunk_id IS NULL
            ORDER BY chunks.id
            """,
            (model,),
        )

    def upsert_embedding(self, chunk_id: int, model: str, vector: list[float]) -> None:
        self.connection.execute(
            """
            INSERT INTO embeddings (chunk_id, model, vector_json, created_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(chunk_id) DO UPDATE SET
                model=excluded.model,
                vector_json=excluded.vector_json,
                created_at=CURRENT_TIMESTAMP
            """,
            (chunk_id, model, json.dumps(vector)),
        )
        self.connection.commit()

    def counts(self) -> dict[str, int]:
        tables = ("products", "articles", "pages", "images", "tags", "chunks", "embeddings")
        return {
            table: self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }

    def insert_run_report(self, counts: dict[str, int], errors: list[str]) -> None:
        self.connection.execute(
            """
            INSERT INTO scrape_runs (
                products_count, articles_count, pages_count, chunks_count, embeddings_count, errors_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                counts.get("products", 0),
                counts.get("articles", 0),
                counts.get("pages", 0),
                counts.get("chunks", 0),
                counts.get("embeddings", 0),
                json.dumps(errors, ensure_ascii=False),
            ),
        )
        self.connection.commit()

    def _replace_images(self, source_type: str, source_id: str, images: Iterable) -> None:
        self.connection.execute(
            "DELETE FROM images WHERE source_type = ? AND source_id = ?",
            (source_type, source_id),
        )
        for image in images:
            self.connection.execute(
                """
                INSERT OR IGNORE INTO images (source_type, source_id, url, alt_text, image_type)
                VALUES (?, ?, ?, ?, ?)
                """,
                (source_type, source_id, image.url, image.alt_text, image.image_type),
            )

    def _replace_tags(self, source_type: str, source_id: str, tags: Iterable[str]) -> None:
        self.connection.execute(
            "DELETE FROM tags WHERE source_type = ? AND source_id = ?",
            (source_type, source_id),
        )
        for tag in sorted(set(tags)):
            self.connection.execute(
                "INSERT OR IGNORE INTO tags (source_type, source_id, tag) VALUES (?, ?, ?)",
                (source_type, source_id, tag),
            )
