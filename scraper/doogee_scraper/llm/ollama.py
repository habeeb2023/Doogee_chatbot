from __future__ import annotations

import re

import requests


class OllamaChatClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: int = 180,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.top_p = top_p

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        return self.chat_messages(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )

    def chat_messages(self, messages: list[dict[str, str]]) -> str:
        # Ollama is a local service: never route it through HTTP(S)_PROXY.
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "messages": messages,
                    "options": {
                        "temperature": self.temperature,
                        "top_p": self.top_p,
                    },
                },
                timeout=self.timeout_seconds,
            )
        response.raise_for_status()
        message = response.json().get("message", {})
        content = message.get("content", "")
        return strip_thinking(content).strip()


def strip_thinking(value: str) -> str:
    return re.sub(r"<think>.*?</think>", "", value or "", flags=re.DOTALL | re.IGNORECASE)
