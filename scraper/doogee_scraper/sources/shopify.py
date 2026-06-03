from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.doogee_scraper.http import HttpClient
from scraper.doogee_scraper.models import ImageRecord, ProductRecord
from scraper.doogee_scraper.normalizers.html import html_to_text, normalize_spaces
from scraper.doogee_scraper.settings import ScraperSettings
from scraper.doogee_scraper.taggers.rules import price_tags, tag_product_type, tag_text


def fetch_products(settings: ScraperSettings, client: HttpClient) -> list[ProductRecord]:
    products: list[ProductRecord] = []
    page = 1
    while True:
        url = (
            f"{settings.base_url}/products.json"
            f"?limit={settings.product_page_limit}&page={page}"
        )
        payload = client.get_json(url, raw_name=f"products-page-{page}.json")
        batch = payload.get("products", [])
        if not batch:
            break
        products.extend(normalize_product(settings.base_url, item) for item in batch)
        if len(batch) < settings.product_page_limit:
            break
        page += 1
    return products


def fetch_collection_members(
    settings: ScraperSettings,
    client: HttpClient,
    collection_handles: tuple[str, ...],
) -> dict[str, set[str]]:
    memberships: dict[str, set[str]] = {}
    for handle in collection_handles:
        url = f"{settings.base_url}/collections/{handle}"
        try:
            html = client.get_text(url, raw_name=f"collection-{handle}.html")
        except Exception:
            continue
        soup = BeautifulSoup(html, "html.parser")
        for link in soup.select("a[href*='/products/']"):
            href = link.get("href") or ""
            product_handle = href.split("/products/")[-1].split("?")[0].strip("/")
            if not product_handle:
                continue
            memberships.setdefault(product_handle, set()).add(handle)
    return memberships


def apply_collection_memberships(
    products: list[ProductRecord],
    memberships: dict[str, set[str]],
) -> list[ProductRecord]:
    for product in products:
        product.collection_handles = sorted(memberships.get(product.handle, set()))
        base_tags = [f"collection_{handle.replace('-', '_')}" for handle in product.collection_handles]
        product.tags = sorted(set(product.tags).union(base_tags))
    return products


def normalize_product(base_url: str, item: dict) -> ProductRecord:
    variants = item.get("variants") or []
    images = [
        ImageRecord(
            url=image.get("src", ""),
            alt_text=normalize_spaces(image.get("alt") or item.get("title", "")),
            image_type="product",
        )
        for image in item.get("images", [])
        if image.get("src")
    ]
    price = first_price(variants, "price")
    compare_at_price = first_price(variants, "compare_at_price")
    available = any(bool(variant.get("available")) for variant in variants)
    body_html = item.get("body_html") or ""
    description = html_to_text(body_html)
    source_url = urljoin(base_url, f"/products/{item.get('handle', '')}")
    base_tags = tag_product_type(item.get("product_type") or "", item.get("title") or "")
    product_tags = []
    for value in item.get("tags", []) or []:
        product_tags.append(value)
    tags = tag_text(
        item.get("title") or "",
        item.get("product_type") or "",
        description,
        " ".join(product_tags),
        base_tags=base_tags + price_tags(price),
    )
    return ProductRecord(
        handle=item.get("handle") or "",
        title=normalize_spaces(item.get("title") or ""),
        source_url=source_url,
        vendor=item.get("vendor") or "",
        product_type=item.get("product_type") or "",
        body_html=body_html,
        description=description,
        price=price,
        compare_at_price=compare_at_price,
        availability="in_stock" if available else "sold_out",
        variants=variants,
        images=images,
        tags=tags,
        raw=item,
    )


def first_price(variants: list[dict], field: str) -> float | None:
    for variant in variants:
        value = variant.get(field)
        if value in (None, ""):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None
