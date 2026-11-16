# Local Web Chat

## Purpose

This is the lightweight local interface for the Doogee knowledge chatbot demo. It uses the existing SQLite knowledge base, local embeddings, and Ollama RAG engine.

It is intentionally simple:

- No frontend build step
- No heavy JavaScript framework
- Static HTML/CSS/JS
- Small Python standard-library web server
- Cached RAG engine for faster repeat questions

## Run

Start Ollama first, then run:

```powershell
python -m app.server
```

Open:

```text
http://127.0.0.1:8000
```

## Fast Model Default

The web app defaults to:

```text
llama3.2
```

This is chosen for responsiveness in the demo UI. You can still use another Ollama model:

```powershell
python -m app.server --chat-model deepseek-r1
```

## Design Notes

- The UI follows the preferred mockup with a dark sidebar, orange action color, chat center, and right-side source/image panel.
- `Top Recommendations` is collapsible using the arrow button in the top-right corner.
- The backend limits context size and retrieves only a small number of chunks by default to keep answers responsive.
- Product image URLs come from the scraped official Doogee data.

## Troubleshooting

If answers are slow:

- Use `--chat-model llama3.2` or another smaller Ollama model.
- Keep `nomic-embed-text` loaded locally.
- Make sure the database has embeddings: `675 / 675` chunks should be embedded.

If the page loads but answers fail:

- Confirm Ollama is running.
- Confirm `data/doogee.sqlite` exists.
- Try a CLI question first:

```powershell
python -m scraper.doogee_scraper.cli ask "Which Doogee phone has the biggest battery?" --chat-model llama3.2
```

## Reviews Tab

The Reviews tab (`/api/reviews`) finds review pages for a keyword on Trustpilot, Yelp, Google Play, Amazon, Reddit and Best Buy. It needs no API keys: each site is queried through Google News search with a `site:` filter (see `scraper/doogee_scraper/reviews.py`).

- Results are links to review pages, not copied review text. A star rating is shown only when the page title states one.
- Match, Site, Period, Rating, Sort and text filters work like the other tabs, and Export CSV saves exactly what the filters leave visible.
- Direct Trustpilot/Reddit requests are blocked, and Google Maps/Yelp business reviews need official API keys, so this tab does not include them.
