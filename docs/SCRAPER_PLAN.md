# Scraper Plan

## Purpose

The scraper is the first project module. It collects public Doogee website information into a local SQLite database so later modules can tag, embed, retrieve, and answer questions from official content.

The API and UI will be built later.

## Current Stack

- Language: Python
- Storage: SQLite
- Embeddings: Ollama `nomic-embed-text`
- HTML parsing: BeautifulSoup
- HTTP: Requests

## What It Collects

- `robots.txt`
- Shopify product JSON from `/products.json`
- Collection membership from public collection pages
- Blog/news posts from `/blogs/all.atom`
- Static public pages like homepage, shipping, refund, privacy, terms, contact, and about pages when available
- Product, article, and page images
- Deterministic tags from product names, categories, specs, prices, and content keywords
- Knowledge chunks for later RAG retrieval
- Optional local embeddings through Ollama

## How To Run

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run scrape without embeddings:

```powershell
python -m scraper.doogee_scraper.cli scrape
```

Run scrape with Ollama embeddings:

```powershell
ollama pull nomic-embed-text
python -m scraper.doogee_scraper.cli scrape --with-embeddings
```

Resume or refresh missing embeddings without scraping again:

```powershell
python -m scraper.doogee_scraper.cli embed
```

Useful options:

```powershell
python -m scraper.doogee_scraper.cli scrape --db data/doogee.sqlite --raw-dir data/raw --delay 0.5
```

## Output

The scraper writes:

- Raw snapshots to `data/raw/`
- SQLite database to `data/doogee.sqlite`

SQLite tables:

- `products`
- `articles`
- `pages`
- `images`
- `tags`
- `chunks`
- `embeddings`
- `scrape_runs`

## Search The Local Knowledge Base

Keyword search:

```powershell
python -m scraper.doogee_scraper.cli search "large battery rugged phone" --mode keyword --limit 5
```

Tag search:

```powershell
python -m scraper.doogee_scraper.cli search --mode tag --tag large_battery --tag rugged_phone --source-type product
```

Semantic search with Ollama embeddings:

```powershell
python -m scraper.doogee_scraper.cli search "phone for camping with a huge battery" --mode semantic --limit 5
```

Image lookup can start from search results because each result prints the first related image URL when available.

## Ask Grounded RAG Questions

The `ask` command retrieves relevant chunks from SQLite, sends them to a local Ollama chat model, and prints an answer with sources.

```powershell
python -m scraper.doogee_scraper.cli ask "Which Doogee phone is good for camping with a huge battery?"
```

Use a specific local chat model:

```powershell
python -m scraper.doogee_scraper.cli ask "Show me large battery rugged phones" --chat-model deepseek-r1
```

Constrain the context:

```powershell
python -m scraper.doogee_scraper.cli ask "Recommend large battery rugged phones" --tag large_battery --tag rugged_phone --source-type product
```

Current local model roles:

- Embeddings: `nomic-embed-text`
- Chat: `deepseek-r1` by default, configurable with `--chat-model`

## First Validation Queries

After a scrape, inspect counts:

```powershell
python - <<'PY'
import sqlite3
db = sqlite3.connect("data/doogee.sqlite")
for table in ["products", "articles", "pages", "images", "tags", "chunks", "embeddings"]:
    print(table, db.execute(f"select count(*) from {table}").fetchone()[0])
PY
```

Find large battery products:

```powershell
python - <<'PY'
import sqlite3
db = sqlite3.connect("data/doogee.sqlite")
for row in db.execute("""
    select p.title, p.price, p.source_url
    from products p
    join tags t on t.source_id = p.handle and t.source_type = 'product'
    where t.tag = 'large_battery'
    order by p.price
    limit 20
"""):
    print(row)
PY
```

## Notes

- Embeddings are optional so scraping can work even if Ollama is not running.
- The scraper avoids cart, checkout, account, and admin areas.
- Failed static pages are reported as warnings because some Shopify policy URLs may differ.
- The deterministic tagger is intentionally simple for the first version. Later, we can add Ollama-assisted tag review while keeping the approved taxonomy controlled.
