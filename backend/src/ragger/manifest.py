"""RG-manifest-titles: tytuł i źródło dokumentu z manifestu banku.

Źródło: dane/PKOBP/manifest.yaml.

Dopasowanie po sha256 pliku (= documents.content_hash). Manifest jest zaufanym plikiem
właściciela korpusu, ale wartości i tak są walidowane (długość, brak znaków sterujących,
tylko http/https w linkach), bo trafiają do payloadu i odpowiedzi API.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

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
    file: str = ""
    link_text: str = (
        ""  # tekst linku z manifestu (przed ewentualnym prefiksem produktu)
    )
    product: str | None = None  # nazwa produktu dopisana z przodu, gdy tytuł ogólny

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


_GENERIC_EXACT = frozenset(
    {
        "ogólne warunki ubezpieczenia",
        "informacja o produkcie ubezpieczeniowym",
        "dokument dot. opłat",
        "dokument dotyczący opłat",
        "karta produktu",
        "regulamin",
        "ważne informacje",
    }
)
_GENERIC_PREFIX = (
    "ogólne warunki ubezpieczenia",
    "informacja o produkcie ubezpieczeniowym",
    "dokument dot. opłat",
    "dokument dotyczący opłat",
    "dokument zawierający informacje o produkcie",
    "dokumentem zawierającym informacje o produkcie",
    "karta produktu",
    "regulamin",
    "ważne informacje",
)
_MAX_GENERIC_WORDS = 8  # dłuższe tytuły same opisują dokument
_OWU = re.compile(r"^ogólne warunki ubezpieczenia", re.IGNORECASE)


def _fold(text: str) -> str:
    """Casefold without diacritics, to compare slugs with Polish titles."""
    text = text.casefold().replace("ł", "l")
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def _slug_name(slug: str) -> str:
    words = " ".join(slug.replace("_", "-").split("-")).split()
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def _product_slug(item: Mapping[str, object]) -> str | None:
    """Full product slug: last segment of the product page, else the file prefix.

    File prefixes are cut at 30 characters, so only a shorter one is complete.
    """
    area = str(item.get("area", ""))
    page = urlparse(str(item.get("source_page") or "")).path.rstrip("/")
    last = PurePosixPath(page).name
    if area.startswith("produkty") and re.fullmatch(r"[a-z0-9][a-z0-9-]*", last):
        return last
    name = PurePosixPath(str(item.get("file", ""))).name
    if "--" in name:
        prefix = name.split("--", 1)[0]
        if len(prefix) < 30 and re.fullmatch(r"[a-z0-9][a-z0-9-]*", prefix):
            return prefix
    return None


def _is_generic(title: str, repeated: bool) -> bool:
    low = " ".join(title.casefold().removesuffix(".pdf").split()).strip(" .:-–—")
    if low in _GENERIC_EXACT or repeated:
        return True
    short = len(low.split()) <= _MAX_GENERIC_WORDS
    return short and low.startswith(_GENERIC_PREFIX)


def product_title(
    title: str,
    product: str | None,
    *,
    repeated: bool = False,
) -> str:
    """`<Produkt> — <tekst linku>` for generic link texts; others unchanged.

    "Ogólne Warunki Ubezpieczenia" is abbreviated to OWU (`Ubezpieczenie turystyczne —
    OWU`). Nothing is added when the title already names the product.
    """
    title = title.removesuffix(".pdf").strip()
    if not product or not _is_generic(title, repeated):
        return title
    if _fold(product) in _fold(title):
        return title
    return f"{product} — {_OWU.sub('OWU', title)}"


def _title_ok(title: str) -> bool:
    """Same rule as `Chunk.title`: a slash inside is fine ("Przelewy zagraniczne/
    walutowe"), only a leading slash or a backslash is rejected."""
    return not title.startswith("/") and "\\" not in title


def load_manifest(
    path: Path, *, products: Mapping[str, str] | None = None
) -> dict[str, ManifestEntry]:
    """sha256 -> wpis. Wpisy bez poprawnego sha256 lub tytułu są pomijane.

    `products` maps a product slug to its proper (Polish) name; otherwise the name is
    the humanized slug. A manifest field `product` wins over both.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as exc:
        raise ManifestError(f"cannot read manifest: {exc.__class__.__name__}") from None
    docs = data.get("documents") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        raise ManifestError("manifest has no `documents` list")
    entries: dict[str, ManifestEntry] = {}
    counts = Counter(
        " ".join(str(i.get("title", "")).casefold().split())
        for i in docs
        if isinstance(i, dict)
    )
    for item in docs:
        if not isinstance(item, dict):
            continue
        sha = str(item.get("sha256", "")).lower()
        title = _text(item.get("title"), _MAX_TITLE)
        if not _SHA256.match(sha) or title is None or not _title_ok(title):
            continue
        slug = _product_slug(item)
        name = _text(item.get("product"), 100) or (
            (products or {}).get(slug or "") or (_slug_name(slug) if slug else None)
        )
        shown = product_title(
            title, name, repeated=counts[" ".join(title.casefold().split())] > 1
        )
        entries[sha] = ManifestEntry(
            sha256=sha,
            title=shown,
            file=str(item.get("file", "")),
            link_text=title,
            product=name if shown != title.removesuffix(".pdf").strip() else None,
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
