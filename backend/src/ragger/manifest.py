"""RG-manifest-titles: tytuł i źródło dokumentu z manifestu banku.

Źródło: dane/PKOBP/manifest.yaml.

Dopasowanie po sha256 pliku (= documents.content_hash). Manifest jest zaufanym plikiem
właściciela korpusu, ale wartości i tak są walidowane (długość, brak znaków sterujących,
tylko http/https w linkach), bo trafiają do payloadu i odpowiedzi API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml  # type: ignore[import-untyped]

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_TITLE = 300
_MAX_URL = 2000
# Klucze metadanych dokumentu pochodzące z manifestu (nie są filtrami wyszukiwania).
SOURCE_KEYS = ("source_url", "source_page", "effective_from")


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class ManifestEntry:
    sha256: str
    title: str
    source_url: str | None
    source_page: str | None
    effective_from: str | None

    def metadata(self) -> dict[str, str]:
        raw = {
            "source_url": self.source_url,
            "source_page": self.source_page,
            "effective_from": self.effective_from,
        }
        return {k: v for k, v in raw.items() if v}


def _text(value: object, limit: int) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    if not text or len(text) > limit or any(ord(c) < 32 for c in text):
        return None
    return text


def _http_url(value: object) -> str | None:
    text = _text(value, _MAX_URL)
    if text is None or not re.match(r"^https?://\S+$", text):
        return None
    return text


def load_manifest(path: Path) -> dict[str, ManifestEntry]:
    """sha256 -> wpis. Wpisy bez poprawnego sha256 lub tytułu są pomijane."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as exc:
        raise ManifestError(f"cannot read manifest: {exc.__class__.__name__}") from None
    docs = data.get("documents") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        raise ManifestError("manifest has no `documents` list")
    entries: dict[str, ManifestEntry] = {}
    for item in docs:
        if not isinstance(item, dict):
            continue
        sha = str(item.get("sha256", "")).lower()
        title = _text(item.get("title"), _MAX_TITLE)
        if not _SHA256.match(sha) or title is None or "/" in title or "\\" in title:
            continue
        entries[sha] = ManifestEntry(
            sha256=sha,
            title=title,
            source_url=_http_url(item.get("url")),
            source_page=_http_url(item.get("source_page")),
            effective_from=_text(item.get("effective_from"), 100),
        )
    return entries


_CACHE: dict[Path, tuple[float, dict[str, ManifestEntry]]] = {}


def manifest_entry(path: Path | None, content_hash: str) -> ManifestEntry | None:
    """Entry for an uploaded file's sha256 from the manifest (cached by mtime).

    Never raises: an unreadable manifest only means the fallback title is used.
    """
    if path is None:
        return None
    try:
        mtime = path.stat().st_mtime
        cached = _CACHE.get(path)
        if cached is None or cached[0] != mtime:
            cached = (mtime, load_manifest(path))
            _CACHE[path] = cached
    except (OSError, ManifestError):
        return None
    return cached[1].get(content_hash)
