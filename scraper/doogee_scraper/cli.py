from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scraper.doogee_scraper.pipeline import DoogeeScraperPipeline
from scraper.doogee_scraper.embeddings.ollama import OllamaEmbedder
from scraper.doogee_scraper.rag.answer import RagEngine
from scraper.doogee_scraper.retrieval.search import KnowledgeSearch
from scraper.doogee_scraper.settings import ScraperSettings


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Scrape Doogee public website knowledge.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scrape_parser = subparsers.add_parser("scrape", help="Run the Doogee scraper")
    scrape_parser.add_argument("--db", default="data/doogee.sqlite", help="SQLite database path")
    scrape_parser.add_argument("--raw-dir", default="data/raw", help="Raw snapshot directory")
    scrape_parser.add_argument("--base-url", default="https://www.doogee.com")
    scrape_parser.add_argument("--ollama-url", default="http://localhost:11434")
    scrape_parser.add_argument("--embedding-model", default="nomic-embed-text")
    scrape_parser.add_argument(
        "--with-embeddings",
        action="store_true",
        help="Generate embeddings with Ollama after scraping",
    )
    scrape_parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Delay between requests in seconds",
    )

    embed_parser = subparsers.add_parser("embed", help="Generate missing chunk embeddings")
    embed_parser.add_argument("--db", default="data/doogee.sqlite", help="SQLite database path")
    embed_parser.add_argument("--ollama-url", default="http://localhost:11434")
    embed_parser.add_argument("--embedding-model", default="nomic-embed-text")

    search_parser = subparsers.add_parser("search", help="Search the local knowledge base")
    search_parser.add_argument("query", nargs="?", default="", help="Search query")
    search_parser.add_argument("--db", default="data/doogee.sqlite", help="SQLite database path")
    search_parser.add_argument("--limit", type=int, default=5)
    search_parser.add_argument(
        "--mode",
        choices=("keyword", "semantic", "tag"),
        default="keyword",
        help="Search strategy",
    )
    search_parser.add_argument("--tag", action="append", default=[], help="Require a tag")
    search_parser.add_argument(
        "--source-type",
        choices=("product", "article", "page"),
        help="Limit results by source type",
    )
    search_parser.add_argument("--ollama-url", default="http://localhost:11434")
    search_parser.add_argument("--embedding-model", default="nomic-embed-text")

    ask_parser = subparsers.add_parser("ask", help="Ask a grounded RAG question")
    ask_parser.add_argument("question", help="Question to answer from the local knowledge base")
    ask_parser.add_argument("--db", default="data/doogee.sqlite", help="SQLite database path")
    ask_parser.add_argument("--limit", type=int, default=6)
    ask_parser.add_argument("--tag", action="append", default=[], help="Require a tag")
    ask_parser.add_argument(
        "--source-type",
        choices=("product", "article", "page"),
        help="Limit context by source type",
    )
    ask_parser.add_argument("--ollama-url", default="http://localhost:11434")
    ask_parser.add_argument("--embedding-model", default="nomic-embed-text")
    ask_parser.add_argument("--chat-model", default="deepseek-r1")

    args = parser.parse_args()

    if args.command == "scrape":
        settings = ScraperSettings(
            base_url=args.base_url,
            raw_dir=Path(args.raw_dir),
            db_path=Path(args.db),
            ollama_url=args.ollama_url,
            embedding_model=args.embedding_model,
            request_delay_seconds=args.delay,
        )
        result = DoogeeScraperPipeline(settings).run(include_embeddings=args.with_embeddings)
        print("Scrape complete.")
        for key, value in result.counts.items():
            print(f"- {key}: {value}")
        if result.errors:
            print("Warnings/errors:")
            for error in result.errors:
                print(f"- {error}")
    elif args.command == "embed":
        settings = ScraperSettings(
            db_path=Path(args.db),
            ollama_url=args.ollama_url,
            embedding_model=args.embedding_model,
        )
        result = DoogeeScraperPipeline(settings).embed_existing_chunks()
        print("Embedding complete.")
        for key, value in result.counts.items():
            print(f"- {key}: {value}")
        if result.errors:
            print("Warnings/errors:")
            for error in result.errors:
                print(f"- {error}")
    elif args.command == "search":
        search = KnowledgeSearch(Path(args.db))
        try:
            if args.mode == "semantic":
                embedder = OllamaEmbedder(args.ollama_url, args.embedding_model)
                results = search.semantic_search(
                    args.query,
                    embedder=embedder,
                    limit=args.limit,
                    tags=args.tag,
                    source_type=args.source_type,
                )
            elif args.mode == "tag":
                if not args.tag:
                    raise SystemExit("Tag search requires at least one --tag value.")
                results = search.tag_search(
                    tags=args.tag,
                    limit=args.limit,
                    source_type=args.source_type,
                )
            else:
                results = search.keyword_search(
                    args.query,
                    limit=args.limit,
                    tags=args.tag,
                    source_type=args.source_type,
                )
            print_results(results)
        finally:
            search.close()
    elif args.command == "ask":
        rag = RagEngine(
            db_path=Path(args.db),
            ollama_url=args.ollama_url,
            embedding_model=args.embedding_model,
            chat_model=args.chat_model,
        )
        try:
            answer = rag.answer(
                args.question,
                limit=args.limit,
                tags=args.tag,
                source_type=args.source_type,
            )
            print_answer(answer)
        finally:
            rag.close()


def print_results(results) -> None:
    if not results:
        print("No results found.")
        return
    for index, result in enumerate(results, start=1):
        print(f"{index}. [{result.source_type}] {result.title}")
        print(f"   score: {result.score:.4f}")
        print(f"   url: {result.source_url}")
        if result.tags:
            print(f"   tags: {', '.join(result.tags[:12])}")
        if result.images:
            print(f"   image: {result.images[0]}")
        preview = " ".join(result.chunk_text.split())[:260]
        print(f"   preview: {preview}")
        print()


def print_answer(answer) -> None:
    print(answer.answer)
    if answer.sources:
        print("\nSources:")
        for index, source in enumerate(answer.sources, start=1):
            print(f"[{index}] {source.title} ({source.source_type})")
            print(f"    {source.source_url}")
        if answer.images:
            print("\nImages:")
            for image in answer.images[:8]:
                print(f"- {image}")


if __name__ == "__main__":
    main()
