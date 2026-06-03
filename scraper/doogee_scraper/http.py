from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import quote

import requests


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        timeout_seconds: int,
        delay_seconds: float,
        raw_dir: Path,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.delay_seconds = delay_seconds
        self.raw_dir = raw_dir
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def get_text(self, url: str, raw_name: str | None = None) -> str:
        time.sleep(self.delay_seconds)
        response = self.session.get(url, timeout=self.timeout_seconds)
        response.raise_for_status()
        text = response.text
        if raw_name:
            self._write_raw(raw_name, text)
        return text

    def get_json(self, url: str, raw_name: str | None = None) -> dict:
        text = self.get_text(url, raw_name)
        return json.loads(text)

    def _write_raw(self, raw_name: str, text: str) -> None:
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        safe_name = quote(raw_name, safe="-_.")
        (self.raw_dir / safe_name).write_text(text, encoding="utf-8")
