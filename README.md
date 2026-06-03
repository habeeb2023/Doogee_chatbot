# Doogee Knowledge Chatbot

A **local-first**, retrieval-augmented (RAG) demo that turns public content from [doogee.com](https://www.doogee.com) into a searchable knowledge base. Ask product questions, compare devices, request images and links, or get support answers grounded in official pages — all running on your machine with **Ollama** and a small Python stack.

> **Note:** This is a research and demo project, not an official DOOGEE product. Answers are only as current as your last scrape. Always confirm prices, stock, and policies on the live store.

![UI mockup](doogee-chatbot-ui-mockup.png)

---

## Table of contents

- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Knowledge base (scrape & embed)](#knowledge-base-scrape--embed)
- [Web chat UI](#web-chat-ui)
- [CLI reference](#cli-reference)
- [HTTP API](#http-api)
- [Project layout](#project-layout)
- [Configuration](#configuration)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)
- [License & data use](#license--data-use)

---

## Features

| Area | What it does |
|------|----------------|
| **Scraper** | Collects products (Shopify JSON), collections, blog posts (Atom feed), static policy pages, and images from the public site. Respects `robots.txt` and avoids cart/checkout/account flows. |
| **Structured store** | SQLite database with products, articles, pages, tags, chunks, and optional embeddings. |
| **Retrieval** | Keyword, tag, and semantic search; product finder with filters; dedicated routing for pictures, product links, and support/policy questions. |
| **RAG answers** | Retrieves relevant chunks, prompts a local Ollama chat model, and returns answers with source URLs. |
| **Web UI** | Dark sidebar chat, orange accents, collapsible recommendations panel, right-hand sources/images — no frontend build step. |
| **Multilingual UI** | English, Chinese (Simplified), German, and French — with language detection, localized system prompts, and optional answer localization. |
| **Conversation memory** | Web API accepts chat history (up to 8 turns) for follow-ups like “what about battery?” or “show me a picture.” |

Example questions the system is built for:

- *Which Doogee phones have the biggest battery?*
- *Recommend a budget rugged phone under $300.*
- *Compare S200X and V Max Play.*
- *Show me images of V Max Plus.*
- *What is the warranty and shipping policy?*

Behavior rules for the assistant are documented in [`docs/CHATBOT_BEHAVIOR_RULES.md`](docs/CHATBOT_BEHAVIOR_RULES.md).

---

## Architecture

```mermaid
flowchart LR
  subgraph ingest [Ingestion]
    Web[doogee.com public pages]
    Scraper[Scraper pipeline]
    Raw[data/raw snapshots]
    DB[(data/doogee.sqlite)]
    Web --> Scraper
    Scraper --> Raw
    Scraper --> DB
  end

  subgraph models [Local models - Ollama]
    Embed[nomic-embed-text]
    Chat[llama3.2 / deepseek-r1 / ...]
  end

  subgraph app [Application]
    CLI[CLI: search / ask]
    API[app/server.py]
    UI[Static HTML/JS]
    API --> UI
  end

  DB --> CLI
  DB --> API
  Embed --> DB
  Chat --> CLI
  Chat --> API
```

**Retrieval paths**

1. **Structured** — tags, product filters, price, category, image/link lookup.
2. **Semantic** — embedding similarity over knowledge chunks.
3. **Hybrid** — product routing + RAG for open-ended questions.

---

## Requirements

| Dependency | Purpose |
|------------|---------|
| **Python 3.10+** | Runtime (3.11+ recommended) |
| **Git** | Clone and version control |
| **[Ollama](https://ollama.com)** | Local embeddings and chat models |
| **Windows / macOS / Linux** | Developed on Windows; paths below use PowerShell where noted |

**Ollama models (minimum)**

```powershell
ollama pull nomic-embed-text
ollama pull llama3.2
```

Optional (used by CLI default and Chinese localization):

```powershell
ollama pull deepseek-r1
```

**Python packages** (from `requirements.txt`):

- `beautifulsoup4` — HTML parsing
- `requests` — HTTP client for scraping

---

## Quick start

### 1. Clone and install

```powershell
git clone https://github.com/habeeb2023/Doogee_chatbot.git
cd Doogee_chatbot

python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS/Linux, activate with `source venv/bin/activate`.

### 2. Start Ollama

Ensure the Ollama daemon is running (`ollama serve` if needed).

### 3. Build the knowledge base

The SQLite database (`data/doogee.sqlite`) is **not** committed to git. You must scrape (and embed) at least once:

```powershell
python -m scraper.doogee_scraper.cli scrape --with-embeddings
```

This fetches live data from doogee.com, writes snapshots under `data/raw/`, and fills `data/doogee.sqlite`. Embedding every chunk can take several minutes depending on hardware.

### 4. Verify in the CLI

```powershell
python -m scraper.doogee_scraper.cli ask "Which Doogee phone has the biggest battery?" --chat-model llama3.2
```

### 5. Launch the web UI

```powershell
python -m app.server
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

**Restart helper (Windows):** stops old listeners and starts the server on port 8000:

```powershell
.\scripts\restart_server.ps1
```

---

## Knowledge base (scrape & embed)

### Scrape only (no Ollama required)

```powershell
python -m scraper.doogee_scraper.cli scrape
```

Useful flags:

| Flag | Default | Description |
|------|---------|-------------|
| `--db` | `data/doogee.sqlite` | SQLite output path |
| `--raw-dir` | `data/raw` | HTML/JSON snapshot directory |
| `--base-url` | `https://www.doogee.com` | Site root |
| `--delay` | `0.5` | Seconds between HTTP requests |
| `--with-embeddings` | off | Run embedding pass after scrape |

### Embed existing chunks (resume)

If you scraped without embeddings, or new chunks were added:

```powershell
python -m scraper.doogee_scraper.cli embed
```

### Inspect table counts

```powershell
python -c "import sqlite3; db=sqlite3.connect('data/doogee.sqlite'); print({t: db.execute(f'select count(*) from {t}').fetchone()[0] for t in ['products','articles','pages','chunks','embeddings']})"
```

For semantic search and RAG, **every chunk should have an embedding**. After a full embed pass you typically want `chunks` count equal to `embeddings` count.

### What gets stored

| Table | Contents |
|-------|----------|
| `products` | Title, handle, price, specs text, URLs, availability hints |
| `articles` | Blog posts from the news feed |
| `pages` | Homepage and policy/support pages |
| `images` | Product and article image URLs |
| `tags` | Deterministic tags (battery, rugged, 5G, etc.) |
| `chunks` | Text segments for retrieval |
| `embeddings` | Vector blobs from `nomic-embed-text` |
| `scrape_runs` | Run metadata and warnings |

The repo includes **sample raw snapshots** under `data/raw/` from a previous run. A fresh `scrape` still contacts the live site to refresh product JSON and content.

---

## Web chat UI

### Run

```powershell
python -m app.server
```

| Option | Default | Description |
|--------|---------|-------------|
| `--host` | `127.0.0.1` | Bind address |
| `--port` | `8000` | Port |
| `--db` | `data/doogee.sqlite` | Database path |
| `--ollama-url` | `http://localhost:11434` | Ollama API |
| `--embedding-model` | `nomic-embed-text` | Embedding model name |
| `--chat-model` | `llama3.2` | Default chat model (fast demo) |

Use a heavier model for deeper reasoning:

```powershell
python -m app.server --chat-model deepseek-r1
```

### UI behavior

- **Left:** conversation and language selector.
- **Center:** chat messages.
- **Right:** sources, product images, and top recommendations (collapsible).
- Product images and links come from scraped official data.
- The server caches a RAG engine instance where possible to speed up repeat questions.

More UI notes: [`docs/WEB_APP.md`](docs/WEB_APP.md).

---

## CLI reference

All commands run as:

```powershell
python -m scraper.doogee_scraper.cli <command> [options]
```

### `scrape`

Build or refresh the SQLite database from the public website.

```powershell
python -m scraper.doogee_scraper.cli scrape --with-embeddings
```

### `embed`

Generate missing chunk embeddings only.

```powershell
python -m scraper.doogee_scraper.cli embed
```

### `search`

| Mode | Example |
|------|---------|
| Keyword (default) | `search "large battery rugged phone" --mode keyword --limit 5` |
| Tag | `search --mode tag --tag large_battery --tag rugged_phone --source-type product` |
| Semantic | `search "phone for camping" --mode semantic --limit 5` |

Shared options: `--db`, `--tag` (repeatable), `--source-type` (`product` \| `article` \| `page`).

### `ask`

Grounded RAG question with printed sources:

```powershell
python -m scraper.doogee_scraper.cli ask "Recommend large battery rugged phones" --chat-model llama3.2
python -m scraper.doogee_scraper.cli ask "Warranty policy" --source-type page --limit 6
```

---

## HTTP API

The web server is a small **stdlib** `ThreadingHTTPServer` (no FastAPI dependency).

### `GET /api/health`

Returns status and API version.

### `GET /`

Serves static files from `app/static/` (`index.html`, `app.js`, `styles.css`, `i18n.js`).

### `POST /api/ask`

JSON body (main fields):

| Field | Type | Description |
|-------|------|-------------|
| `question` | string | **Required.** User message |
| `history` | array | Prior `{role, content}` turns |
| `language` | string | `en`, `zh`, `de`, or `fr` (auto-detected from text if omitted) |
| `context_products` | array | Handles/titles for follow-up context |
| `tags` | string[] | Optional tag filters for RAG |
| `source_type` | string | Optional `product`, `article`, or `page` |
| `chat_model` | string | Override Ollama chat model |
| `retrieval_limit` | number | Max chunks (UI default tuned for speed) |
| `temperature`, `top_p` | number | Generation settings |

Response includes `answer`, `sources`, `images`, routing `handler`, and timing metadata.

---

## Project layout

```text
Doogee_chatbot/
├── app/
│   ├── server.py          # Web server + API routing
│   └── static/            # Chat UI (HTML/CSS/JS)
├── scraper/
│   └── doogee_scraper/
│       ├── cli.py         # scrape | embed | search | ask
│       ├── pipeline.py    # Scrape orchestration
│       ├── rag/           # Answer generation
│       ├── retrieval/     # Search, products, support
│       ├── sources/       # Shopify, blog, pages
│       ├── embeddings/    # Ollama embedder
│       └── llm/           # Ollama chat client
├── data/
│   ├── raw/               # Scraped snapshots (committed)
│   └── doogee.sqlite      # Local DB (gitignored — build via scrape)
├── docs/                  # Blueprint, scraper plan, behavior rules
├── scripts/
│   └── restart_server.ps1
├── tests/                 # unittest routing & i18n tests
├── requirements.txt
└── doogee-chatbot-ui-mockup.png
```

---

## Configuration

Defaults live in code (no `.env` required):

| Setting | Location | Default |
|---------|----------|---------|
| Site URL | `scraper/doogee_scraper/settings.py` | `https://www.doogee.com` |
| Embedding model | settings / CLI / server | `nomic-embed-text` |
| CLI chat model | CLI `ask` | `deepseek-r1` |
| Web chat model | `app/server.py` `AppConfig` | `llama3.2` |
| Chinese chat model | `scraper/doogee_scraper/i18n.py` | `deepseek-r1` |
| Request delay | settings | `0.5` s |
| Product page limit | settings | `250` |

Override at runtime via CLI flags or `--chat-model` on the web server.

---

## Tests

Pure `unittest` (no extra test dependencies):

```powershell
python -m unittest discover -s tests -v
```

Covers language detection, picture/link/support routing, and related helpers.

---

## Troubleshooting

| Problem | What to try |
|---------|-------------|
| **“No such file: doogee.sqlite”** | Run `scrape` (and `embed` if using semantic/RAG). |
| **Slow answers** | Use `llama3.2` for the web UI; reduce load on GPU/CPU; confirm embeddings finished (`chunks` ≈ `embeddings`). |
| **Empty or weak semantic results** | Run `embed` after scrape; confirm Ollama is up and `nomic-embed-text` is pulled. |
| **Connection errors to Ollama** | Start Ollama; check `http://localhost:11434`. |
| **Scrape warnings on policy URLs** | Some Shopify policy paths vary; warnings are logged in `scrape_runs` — non-fatal. |
| **Port already in use** | On Windows, run `.\scripts\restart_server.ps1` or change `--port`. |

CLI sanity check before opening the browser:

```powershell
python -m scraper.doogee_scraper.cli ask "What is the shipping policy?" --chat-model llama3.2
```

---

## Documentation

| Document | Description |
|----------|-------------|
| [`docs/PROJECT_BLUEPRINT.md`](docs/PROJECT_BLUEPRINT.md) | Full architecture, data model, tag taxonomy, roadmap |
| [`docs/SCRAPER_PLAN.md`](docs/SCRAPER_PLAN.md) | Scraper sources, tables, validation queries |
| [`docs/WEB_APP.md`](docs/WEB_APP.md) | Local web UI setup and performance notes |
| [`docs/CHATBOT_BEHAVIOR_RULES.md`](docs/CHATBOT_BEHAVIOR_RULES.md) | Customer-service behavior, grounding, and safety rules |

---

## License & data use

- **Code:** Add a license file if you plan to open-source formally; until then, treat the repository as private demo code unless stated otherwise.
- **Website content:** Product copy, images, and policies belong to **DOOGEE** and [doogee.com](https://www.doogee.com). Use scraped data only for personal research, demos, and internal evaluation. Do not republish scraped content as your own catalog.
- **Scraping:** The scraper targets **public** pages allowed by `robots.txt`, uses polite delays, and does not automate purchases or accounts.

---

## Repository

**GitHub:** [https://github.com/habeeb2023/Doogee_chatbot](https://github.com/habeeb2023/Doogee_chatbot)

**Typical update workflow:**

```powershell
git add README.md
git commit -m "Add detailed project README"
git push
```
