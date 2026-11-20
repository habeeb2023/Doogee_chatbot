from __future__ import annotations

import requests


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def embed(self, text: str) -> list[float]:
        # Ollama is a local service: never route it through HTTP(S)_PROXY.
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": text, "keep_alive": "30m"},
                timeout=self.timeout_seconds,
            )
        response.raise_for_status()
        payload = response.json()
        embedding = payload.get("embedding")
        if not isinstance(embedding, list):
            raise ValueError(f"Ollama returned no embedding for model {self.model}")
        return [float(value) for value in embedding]
