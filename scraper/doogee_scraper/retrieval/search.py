from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from scraper.doogee_scraper.embeddings.ollama import OllamaEmbedder
from scraper.doogee_scraper.retrieval.support import search_terms


@dataclass
class SearchResult:
    source_type: str
    source_id: str
    title: str
    source_url: str
    chunk_text: str
    score: float
    tags: list[str]
    images: list[str]


class KnowledgeSearch:
    def __init__(self, db_path: Path) -> None:
        self.connection = sqlite3.connect(db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row

    def close(self) -> None:
        self.connection.close()

    def keyword_search(
        self,
        query: str,
        limit: int = 5,
        tags: list[str] | None = None,
        source_type: str | None = None,
    ) -> list[SearchResult]:
        terms = search_terms(query) or [
            term.lower() for term in query.split() if len(term.strip()) >= 3
        ]
        rows = self._candidate_chunks(tags=tags, source_type=source_type)
        scored: list[SearchResult] = []

        for row in rows:
            text = row["chunk_text"].lower()
            title = row["title"].lower()
            score = sum(text.count(term) + (2 * title.count(term)) for term in terms)
            if score <= 0:
                continue
            scored.append(self._row_to_result(row, float(score)))

        return sorted(scored, key=lambda result: result.score, reverse=True)[:limit]

    def semantic_search(
        self,
        query: str,
        embedder: OllamaEmbedder,
        limit: int = 5,
        tags: list[str] | None = None,
        source_type: str | None = None,
    ) -> list[SearchResult]:
        query_vector = embedder.embed(query)
        rows = self._embedded_candidate_chunks(
            model=embedder.model,
            tags=tags,
            source_type=source_type,
        )
        scored = [
            self._row_to_result(row, cosine_similarity(query_vector, json.loads(row["vector_json"])))
            for row in rows
        ]
        return sorted(scored, key=lambda result: result.score, reverse=True)[:limit]

    def tag_search(
        self,
        tags: list[str],
        limit: int = 20,
        source_type: str | None = None,
    ) -> list[SearchResult]:
        rows = self._candidate_chunks(tags=tags, source_type=source_type)
        results: list[SearchResult] = []
        seen_sources: set[tuple[str, str]] = set()

        for row in rows:
            source_key = (row["source_type"], row["source_id"])
            if source_key in seen_sources:
                continue
            seen_sources.add(source_key)
            results.append(self._row_to_result(row, 1.0))
            if len(results) >= limit:
                break

        return results

    def _candidate_chunks(
        self,
        tags: list[str] | None = None,
        source_type: str | None = None,
    ) -> list[sqlite3.Row]:
        params: list[object] = []
        where = []
        if source_type:
            where.append("chunks.source_type = ?")
            params.append(source_type)
        if tags:
            placeholders = ",".join("?" for _ in tags)
            where.append(
                f"""
                chunks.id IN (
                    SELECT c.id
                    FROM chunks c
                    JOIN tags t
                      ON t.source_type = c.source_type
                     AND t.source_id = c.source_id
                    WHERE t.tag IN ({placeholders})
                    GROUP BY c.id
                    HAVING COUNT(DISTINCT t.tag) = ?
                )
                """
            )
            params.extend(tags)
            params.append(len(set(tags)))
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        return list(
            self.connection.execute(
                f"""
                SELECT chunks.*
                FROM chunks
                {where_sql}
                ORDER BY chunks.id
                """,
                params,
            )
        )

    def _embedded_candidate_chunks(
        self,
        model: str,
        tags: list[str] | None = None,
        source_type: str | None = None,
    ) -> list[sqlite3.Row]:
        chunk_rows = self._candidate_chunks(tags=tags, source_type=source_type)
        chunk_ids = [row["id"] for row in chunk_rows]
        if not chunk_ids:
            return []
        placeholders = ",".join("?" for _ in chunk_ids)
        params = [model, *chunk_ids]
        return list(
            self.connection.execute(
                f"""
                SELECT chunks.*, embeddings.vector_json
                FROM chunks
                JOIN embeddings ON embeddings.chunk_id = chunks.id
                WHERE embeddings.model = ?
                  AND chunks.id IN ({placeholders})
                """,
                params,
            )
        )

    def _row_to_result(self, row: sqlite3.Row, score: float) -> SearchResult:
        tags = json.loads(row["tags_json"])
        images = [
            image_row["url"]
            for image_row in self.connection.execute(
                """
                SELECT url
                FROM images
                WHERE source_type = ? AND source_id = ?
                ORDER BY id
                LIMIT 5
                """,
                (row["source_type"], row["source_id"]),
            )
        ]
        return SearchResult(
            source_type=row["source_type"],
            source_id=row["source_id"],
            title=row["title"],
            source_url=row["source_url"],
            chunk_text=row["chunk_text"],
            score=score,
            tags=tags,
            images=images,
        )


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)
