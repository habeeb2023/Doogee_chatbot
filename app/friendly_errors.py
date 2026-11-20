"""Turn raw Python/requests/Ollama errors into plain-language messages with an optional fix command."""
from __future__ import annotations

import sqlite3

import requests


def explain(exc: BaseException, ollama_url: str = "http://localhost:11434", model: str | None = None) -> tuple[str, str | None]:
    """Return (plain message, fix command or None)."""
    text = str(exc)
    low = text.lower()

    if isinstance(exc, requests.exceptions.HTTPError) and exc.response is not None:
        status = exc.response.status_code
        if status == 404 and ("model" in low or "not found" in low or "/api/" in low):
            name = model or "llama3.2"
            return (
                f"Ollama is running, but the model \"{name}\" is not installed on this computer.",
                f"ollama pull {name}",
            )
        if status >= 500:
            return (
                "Ollama hit an internal problem while answering (it may have run out of memory).",
                "ollama ps",
            )

    if isinstance(exc, requests.exceptions.ConnectionError) or "connection refused" in low or "actively refused" in low:
        if "11434" in text or "ollama" in low or ollama_url in text:
            return (
                f"I can't reach Ollama at {ollama_url}. It is probably not running.",
                "ollama serve",
            )
        return ("I couldn't connect to the internet or the website. Check your connection and try again.", None)

    if isinstance(exc, requests.exceptions.Timeout) or "timed out" in low:
        if "11434" in text or "ollama" in low:
            return (
                "Ollama is taking too long to answer. The model is probably still loading, or your computer is short on memory. Wait a minute and ask again.",
                "ollama ps",
            )
        return ("The website took too long to respond. Try again in a moment.", None)

    if isinstance(exc, requests.exceptions.SSLError):
        return ("I couldn't make a secure connection to that website.", None)

    if isinstance(exc, sqlite3.Error) or "no such table" in low or "unable to open database" in low:
        return (
            "I can't read my product knowledge database. It may not have been built yet.",
            "python -m scraper.doogee_scraper.cli scrape",
        )

    if isinstance(exc, (PermissionError,)):
        return ("I don't have permission to read or write a file I need. Close any program that is using it and try again.", None)

    if isinstance(exc, FileNotFoundError):
        return (f"A file I need is missing: {getattr(exc, 'filename', None) or text}", None)

    if isinstance(exc, ModuleNotFoundError):
        pkg = getattr(exc, "name", None) or "the missing package"
        return (f"A required Python package is not installed: {pkg}.", f"pip install {pkg}")

    return ("Something unexpected went wrong on my side.", None)


def error_payload(
    exc: BaseException,
    ollama_url: str = "http://localhost:11434",
    model: str | None = None,
    inline_fix: bool = True,
) -> dict:
    """JSON body for an error response. `detail` keeps the raw error for troubleshooting."""
    message, fix = explain(exc, ollama_url, model)
    shown = message
    if fix and inline_fix:
        shown = f"{message} To fix it, run this in a terminal: {fix}"
    payload = {"error": shown, "detail": str(exc)}
    if fix:
        payload["fix"] = fix
        payload["message"] = message
    return payload
