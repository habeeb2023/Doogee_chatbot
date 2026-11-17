"""User settings kept in a local JSON file: which LLM each feature uses, and review-API keys.

The file lives in ``data/settings.json`` (git-ignored). Keys are stored in plain text on this
machine only; the web API never sends a saved key back to the browser, only a masked hint.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

# Features that can each use their own Ollama model. "" means "automatic" (the app's default).
FEATURES: dict[str, str] = {
    "chat": "Chat assistant",
    "search": "Web Search insights",
    "reviews": "Reviews insights",
    "alerts": "Alerts insights",
    "report": "Combined report",
}

# key name -> label shown in Settings
KEY_FIELDS: dict[str, str] = {
    "google_places": "Google Places API key",
    "yelp": "Yelp Fusion API key",
    "reddit_client_id": "Reddit client ID",
    "reddit_client_secret": "Reddit client secret",
}

DEFAULT_YELP_LOCATION = "United States"
_MAX_VALUE = 300


def mask(value: str) -> str:
    """Hint that a key is saved without revealing it: ``••••wxyz``."""
    value = value or ""
    if not value:
        return ""
    return "••••" + (value[-4:] if len(value) >= 12 else "")


class AppSettings:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    # —— storage ——
    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2, ensure_ascii=False)
            os.replace(temp_name, self.path)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    # —— reading ——
    def model_for(self, feature: str) -> str:
        models = self._read().get("models")
        value = models.get(feature, "") if isinstance(models, dict) else ""
        return value.strip() if isinstance(value, str) else ""

    def key(self, name: str) -> str:
        keys = self._read().get("keys")
        value = keys.get(name, "") if isinstance(keys, dict) else ""
        return value.strip() if isinstance(value, str) else ""

    def keys(self) -> dict[str, str]:
        return {name: self.key(name) for name in KEY_FIELDS}

    def yelp_location(self) -> str:
        value = self._read().get("yelp_location")
        return value.strip() if isinstance(value, str) and value.strip() else DEFAULT_YELP_LOCATION

    def public(self) -> dict[str, Any]:
        """Everything the Settings page needs, with keys masked."""
        return {
            "features": FEATURES,
            "models": {feature: self.model_for(feature) for feature in FEATURES},
            "keys": {
                name: {"label": label, "saved": bool(self.key(name)), "hint": mask(self.key(name))}
                for name, label in KEY_FIELDS.items()
            },
            "yelp_location": self.yelp_location(),
        }

    # —— writing ——
    def update(self, payload: dict[str, Any]) -> None:
        """Apply a partial update.

        ``models``: ``{feature: model}`` (empty string = automatic).
        ``keys``: ``{name: value}``; an empty/missing value leaves the saved key untouched.
        ``clear_keys``: names to delete. ``yelp_location``: text.
        """
        with self._lock:
            data = self._read()
            models = data.get("models") if isinstance(data.get("models"), dict) else {}
            keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}

            incoming_models = payload.get("models")
            if isinstance(incoming_models, dict):
                for feature, value in incoming_models.items():
                    if feature in FEATURES and isinstance(value, str):
                        models[feature] = value.strip()[:_MAX_VALUE]

            incoming_keys = payload.get("keys")
            if isinstance(incoming_keys, dict):
                for name, value in incoming_keys.items():
                    if name in KEY_FIELDS and isinstance(value, str) and value.strip():
                        keys[name] = value.strip()[:_MAX_VALUE]

            clear = payload.get("clear_keys")
            if isinstance(clear, list):
                for name in clear:
                    keys.pop(name, None)

            location = payload.get("yelp_location")
            if isinstance(location, str):
                data["yelp_location"] = location.strip()[:_MAX_VALUE]

            data["models"], data["keys"] = models, keys
            self._write(data)
