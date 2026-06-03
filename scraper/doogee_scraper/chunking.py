from __future__ import annotations

from scraper.doogee_scraper.models import ArticleRecord, KnowledgeChunk, PageRecord, ProductRecord


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    clean = "\n".join(line.strip() for line in (text or "").splitlines() if line.strip())
    if not clean:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + max_chars, len(clean))
        if end < len(clean):
            boundary = clean.rfind("\n", start, end)
            if boundary > start + 300:
                end = boundary
        chunk = clean[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(clean):
            break
        start = max(0, end - overlap)
    return chunks


def product_chunks(product: ProductRecord) -> list[KnowledgeChunk]:
    text = "\n".join(
        part
        for part in (
            product.title,
            f"Product type: {product.product_type}",
            f"Price: {product.price} {product.currency}" if product.price is not None else "",
            f"Availability: {product.availability}",
            product.description,
        )
        if part
    )
    return [
        KnowledgeChunk(
            source_type="product",
            source_id=product.handle,
            source_url=product.source_url,
            title=product.title,
            chunk_text=value,
            chunk_index=index,
            tags=product.tags,
        )
        for index, value in enumerate(chunk_text(text))
    ]


def article_chunks(article: ArticleRecord) -> list[KnowledgeChunk]:
    return [
        KnowledgeChunk(
            source_type="article",
            source_id=article.handle,
            source_url=article.source_url,
            title=article.title,
            chunk_text=value,
            chunk_index=index,
            tags=article.tags,
        )
        for index, value in enumerate(chunk_text(f"{article.title}\n{article.content_text}"))
    ]


def page_chunks(page: PageRecord) -> list[KnowledgeChunk]:
    return [
        KnowledgeChunk(
            source_type="page",
            source_id=page.path,
            source_url=page.source_url,
            title=page.title,
            chunk_text=value,
            chunk_index=index,
            tags=page.tags,
        )
        for index, value in enumerate(chunk_text(f"{page.title}\n{page.content_text}"))
    ]
