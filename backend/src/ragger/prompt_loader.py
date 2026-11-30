"""QA-02: repo-first prompts with optional Langfuse label fetch and in-memory cache."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx

from ragger.config import Settings

_LOG = logging.getLogger(__name__)
_DEFAULT_LABEL = "production"


def repo_prompts_dir() -> Path:
    """Monorepo `prompts/` at repository root (sibling of `backend/`)."""
    return Path(__file__).resolve().parents[3] / "prompts"


class PromptLoader:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._client = client
        self._cache: dict[tuple[str, str], str] = {}
        public = settings.langfuse_public_key.get_secret_value().strip()
        secret = settings.langfuse_secret_key.get_secret_value().strip()
        self._langfuse_auth = (public, secret) if public and secret else None
        self._langfuse_base = str(settings.langfuse_base_url).rstrip("/")

    def read_repo(self, name: str) -> str:
        path = repo_prompts_dir() / f"{name}.md"
        return path.read_text(encoding="utf-8").strip()

    async def _fetch_langfuse(self, name: str, label: str) -> str | None:
        if self._langfuse_auth is None:
            return None
        url = f"{self._langfuse_base}/api/public/v2/prompts/{name}"
        try:
            response = await self._client.get(
                url,
                params={"label": label},
                auth=self._langfuse_auth,
                timeout=5.0,
            )
            if response.status_code >= 400:
                return None
            data = response.json()
            prompt = data.get("prompt")
            if isinstance(prompt, str) and prompt.strip():
                return prompt.strip()
        except (httpx.HTTPError, ValueError, TypeError):
            _LOG.warning("langfuse_prompt_unavailable prompt=%s", name)
        return None

    async def get(self, name: str, *, label: str = _DEFAULT_LABEL) -> str:
        key = (name, label)
        if key in self._cache:
            return self._cache[key]
        repo_text = self.read_repo(name)
        remote = await self._fetch_langfuse(name, label)
        text = remote if remote is not None else repo_text
        self._cache[key] = text
        return text
