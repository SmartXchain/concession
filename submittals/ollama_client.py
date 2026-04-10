"""Single integration point for talking to Ollama.

All Django code that needs to generate text, create a model, or delete a model
goes through here. Views do not instantiate HTTP clients directly.
"""

from __future__ import annotations

import httpx
from django.conf import settings


class OllamaError(RuntimeError):
    """Raised on any failure talking to Ollama."""


class OllamaClient:
    def __init__(self, base_url: str, timeout: float = 600.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def generate(self, model: str, prompt: str) -> str:
        """Run a single-shot generation. Blocks until the model returns."""
        try:
            r = httpx.post(
                self._url("/api/generate"),
                json={"model": model, "prompt": prompt, "stream": False},
                timeout=self.timeout,
            )
            r.raise_for_status()
            return r.json().get("response", "")
        except httpx.HTTPError as e:
            raise OllamaError(f"/api/generate failed: {e}") from e

    def create_model(self, name: str, from_model: str, system: str = "") -> None:
        """Create or replace an Ollama model.

        Uses the structured /api/create payload that Ollama >= 0.20 requires
        (`model`, `from`, `system`). First call for a given base model also
        pulls that base model, which can take several minutes on a cold volume.
        """
        payload: dict = {
            "model": name,
            "from": from_model,
            "stream": False,
        }
        if system:
            payload["system"] = system
        try:
            r = httpx.post(
                self._url("/api/create"),
                json=payload,
                timeout=self.timeout,
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise OllamaError(f"/api/create failed for {name!r}: {e}") from e

    def delete_model(self, name: str) -> None:
        try:
            r = httpx.request(
                "DELETE",
                self._url("/api/delete"),
                json={"model": name},
                timeout=30.0,
            )
            # Ollama returns 404 if the model was already gone; treat as success.
            if r.status_code == 404:
                return
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise OllamaError(f"/api/delete failed for {name!r}: {e}") from e


def get_client() -> OllamaClient:
    return OllamaClient(settings.OLLAMA_BASE_URL)
