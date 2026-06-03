from __future__ import annotations

import xml.etree.ElementTree as ET
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.doogee_scraper.http import HttpClient
from scraper.doogee_scraper.models import ArticleRecord
from scraper.doogee_scraper.normalizers.html import (
    extract_images,
    html_to_text,
    page_title,
    slug_from_url,
)
from scraper.doogee_scraper.settings import ScraperSettings
from scraper.doogee_scraper.taggers.rules import tag_text


ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def fetch_blog_articles(settings: ScraperSettings, client: HttpClient) -> list[ArticleRecord]:
    articles_by_url = fetch_atom_articles(settings, client)
    discovered_urls = discover_blog_urls(settings, client)

    for source_url in discovered_urls:
        if source_url in articles_by_url:
            continue
        try:
            article = fetch_article_page(settings, client, source_url)
        except Exception:
            continue
        articles_by_url[source_url] = article

    return list(articles_by_url.values())


def fetch_atom_articles(
    settings: ScraperSettings,
    client: HttpClient,
) -> dict[str, ArticleRecord]:
    url = f"{settings.base_url}/blogs/all.atom"
    xml_text = client.get_text(url, raw_name="blogs-all.atom")
    root = ET.fromstring(xml_text)
    articles: dict[str, ArticleRecord] = {}

    for entry in root.findall("atom:entry", ATOM_NS):
        link_node = entry.find("atom:link[@rel='alternate']", ATOM_NS)
        source_url = link_node.attrib.get("href", "") if link_node is not None else ""
        title = text_of(entry, "title")
        content_html = text_of(entry, "content")
        content_text = html_to_text(content_html)
        author_node = entry.find("atom:author/atom:name", ATOM_NS)
        author = author_node.text or "" if author_node is not None else ""
        handle = slug_from_url(source_url or title)
        tags = tag_text(
            title,
            content_text,
            base_tags=("blog_post", "news", "official_website"),
        )
        articles[source_url] = ArticleRecord(
            handle=handle,
            title=title,
            source_url=source_url,
            published_at=text_of(entry, "published"),
            updated_at=text_of(entry, "updated"),
            author=author,
            content_html=content_html,
            content_text=content_text,
            images=extract_images(content_html, settings.base_url, image_type="article"),
            tags=tags,
        )

    return articles


def discover_blog_urls(settings: ScraperSettings, client: HttpClient, max_pages: int = 10) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    empty_pages = 0

    for page in range(1, max_pages + 1):
        suffix = "" if page == 1 else f"?page={page}"
        html = client.get_text(
            f"{settings.base_url}/blogs/all{suffix}",
            raw_name=f"blogs-all-page-{page}.html",
        )
        soup = BeautifulSoup(html, "html.parser")
        page_new = 0
        for link in soup.select("a[href*='/blogs/all/']"):
            href = link.get("href") or ""
            if href.endswith("/blogs/all") or "/tagged/" in href:
                continue
            source_url = urljoin(settings.base_url, href.split("?")[0])
            if source_url in seen:
                continue
            seen.add(source_url)
            urls.append(source_url)
            page_new += 1
        empty_pages = empty_pages + 1 if page_new == 0 else 0
        if empty_pages >= 2:
            break

    return urls


def fetch_article_page(
    settings: ScraperSettings,
    client: HttpClient,
    source_url: str,
) -> ArticleRecord:
    handle = slug_from_url(source_url)
    html = client.get_text(source_url, raw_name=f"blog-{handle}.html")
    title = page_title(html, fallback=handle.replace("-", " ").title())
    content_text = html_to_text(html)
    tags = tag_text(
        title,
        content_text,
        base_tags=("blog_post", "news", "official_website"),
    )
    return ArticleRecord(
        handle=handle,
        title=title,
        source_url=source_url,
        content_html=html,
        content_text=content_text,
        images=extract_images(html, settings.base_url, image_type="article"),
        tags=tags,
    )


def text_of(entry: ET.Element, name: str) -> str:
    node = entry.find(f"atom:{name}", ATOM_NS)
    return node.text or "" if node is not None else ""
