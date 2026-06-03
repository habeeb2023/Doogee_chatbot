from __future__ import annotations

from urllib.parse import urljoin

from scraper.doogee_scraper.http import HttpClient
from scraper.doogee_scraper.models import PageRecord
from scraper.doogee_scraper.normalizers.html import extract_images, html_to_text, page_title
from scraper.doogee_scraper.settings import ScraperSettings
from scraper.doogee_scraper.taggers.rules import tag_text


def fetch_static_pages(
    settings: ScraperSettings,
    client: HttpClient,
    paths: tuple[str, ...],
) -> tuple[list[PageRecord], list[str]]:
    pages: list[PageRecord] = []
    errors: list[str] = []
    for path in paths:
        url = urljoin(settings.base_url, path)
        raw_name = "page-home.html" if path == "/" else f"page-{path.strip('/').replace('/', '-')}.html"
        try:
            html = client.get_text(url, raw_name=raw_name)
        except Exception as exc:
            errors.append(f"{url}: {exc}")
            continue
        text = html_to_text(html)
        title = page_title(html, fallback=path)
        tags = tag_text(
            title,
            text,
            base_tags=("official_website", "homepage" if path == "/" else "support_page"),
        )
        pages.append(
            PageRecord(
                path=path,
                title=title,
                source_url=url,
                content_html=html,
                content_text=text,
                images=extract_images(html, settings.base_url, image_type="page"),
                tags=tags,
            )
        )
    return pages, errors
