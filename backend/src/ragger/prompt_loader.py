"""QA-02: repo-first prompts with optional Langfuse label fetch and in-memory cache.

Admin overrides (SQLite) win over Langfuse and repo defaults.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx

from ragger.config import Settings

_LOG = logging.getLogger(__name__)
_DEFAULT_LABEL = "production"

OverrideGet = Callable[[str], str | None]


def repo_prompts_dir() -> Path:
    """Monorepo `prompts/` at repository root (sibling of `backend/`)."""
    return Path(__file__).resolve().parents[3] / "prompts"


@dataclass(frozen=True)
class ResolvedPrompt:
    text: str
    source: Literal["langfuse", "repo", "override"]
    label: str | None
    version: int | str | None

    @classmethod
    def local(cls, text: str, source: Literal["repo", "override"]) -> ResolvedPrompt:
        return cls(text, source, None, hashlib.sha256(text.encode()).hexdigest())


class PromptLoader:
    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient,
        *,
        override_get: OverrideGet | None = None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._override_get = override_get
        self._cache: dict[tuple[str, str], ResolvedPrompt] = {}
        public = settings.langfuse_public_key.get_secret_value().strip()
        secret = settings.langfuse_secret_key.get_secret_value().strip()
        self._langfuse_auth = (public, secret) if public and secret else None
        self._langfuse_base = str(settings.langfuse_base_url).rstrip("/")

    def read_repo(self, name: str) -> str:
        path = repo_prompts_dir() / f"{name}.md"
        return path.read_text(encoding="utf-8").strip()

    def invalidate(self, name: str | None = None) -> None:
        if name is None:
            self._cache.clear()
            return
        for key in [k for k in self._cache if k[0] == name]:
            del self._cache[key]

    async def _fetch_langfuse(self, name: str, label: str) -> ResolvedPrompt | None:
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
            if not isinstance(data, dict):
                return None
            prompt = data.get("prompt")
            if isinstance(prompt, str) and prompt.strip():
                version = data.get("version")
                return ResolvedPrompt(
                    prompt.strip(),
                    "langfuse",
                    label,
                    version if type(version) is int and version > 0 else None,
                )
        except (httpx.HTTPError, ValueError, TypeError):
            _LOG.warning("langfuse_prompt_unavailable prompt=%s", name)
        return None

    async def get(self, name: str, *, label: str = _DEFAULT_LABEL) -> str:
        return (await self.resolve(name, label=label)).text

    async def resolve(
        self, name: str, *, label: str = _DEFAULT_LABEL
    ) -> ResolvedPrompt:
        key = (name, label)
        if key in self._cache:
            return self._cache[key]
        if self._override_get is not None:
            override = self._override_get(name)
            if override is not None and override.strip():
                resolved = ResolvedPrompt.local(override.strip(), "override")
                self._cache[key] = resolved
                return resolved
        repo_text = self.read_repo(name)
        remote = await self._fetch_langfuse(name, label)
        resolved = remote or ResolvedPrompt.local(repo_text, "repo")
        self._cache[key] = resolved
        return resolved
