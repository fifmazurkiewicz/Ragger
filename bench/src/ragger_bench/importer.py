"""Import a per-bank download manifest (dane/<Bank>/manifest.yaml) into bench/corpus/manifest.yaml.

The download agent writes one manifest per bank with Polish free-text dates; the bench manifest
needs stable ids, a bank slug, a document type and paths relative to bench/corpus/.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import unicodedata
from pathlib import Path
from typing import Any

from .models import DocType, Manifest, ManifestEntry

MONTHS = {
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
    "lipca": 7, "sierpnia": 8, "wrzesnia": 9, "pazdziernika": 10, "listopada": 11, "grudnia": 12,
}  # fmt: skip


def ascii_slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L"))
    text = text.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def parse_polish_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    if not value:
        return None
    text = ascii_slug(str(value))
    if m := re.fullmatch(r"(\d{1,2})-(\d{1,2})-(\d{4})", text):  # 06.03.2026
        day, month, year = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r"(\d{1,2})-([a-z]+)-(\d{4})(?:-r)?", text):  # 1 września 2024 r.
        if m[2] not in MONTHS:
            return None
        day, month, year = int(m[1]), MONTHS[m[2]], int(m[3])
    else:
        return None
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def doc_type(area: str, title: str) -> DocType:
    area, t = area.lower(), title.lower()
    if area == "toip":
        return DocType.TOIP
    if area == "oprocentowanie":
        return DocType.RATES
    if "dokument dotyczący opłat" in t or "dokument dotyczacy oplat" in t:
        return DocType.FID
    if "regulamin" in t:
        return DocType.REGULATION
    if "warunki" in t or "owu" in t.split():
        return DocType.TERMS
    if "przewodnik" in t or "instrukcja" in t:
        return DocType.GUIDE
    return DocType.PRODUCT


def import_manifest(
    source: Path, corpus_dir: Path, bank_id: str | None = None
) -> list[ManifestEntry]:
    import yaml

    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    bank = bank_id or ascii_slug(str(data.get("bank", "")))
    if not bank:
        raise ValueError("brak nazwy banku: podaj --bank-id")
    base = Path(os.path.relpath(source.parent.resolve(), corpus_dir.resolve()))
    out = []
    for item in data.get("documents") or []:
        file = str(item["file"])
        stem = ascii_slug(Path(file).with_suffix("").as_posix())
        out.append(
            ManifestEntry(
                id=f"{bank}-{stem}"[:120].rstrip("-"),
                file=(base / file).as_posix(),
                title=str(item.get("title", "")),
                url=str(item["url"]),
                bank=bank,
                type=doc_type(str(item.get("area", "")), str(item.get("title", ""))),
                version_date=parse_polish_date(item.get("effective_from")),
                sha256=str(item["sha256"]),
                pages=int(item["pages"]),
            )
        )
    return out


def merge(current: Manifest, imported: list[ManifestEntry]) -> Manifest:
    """Replace entries of the imported bank(s), keep the others."""
    banks = {e.bank for e in imported}
    kept = [d for d in current.documents if d.bank not in banks]
    return Manifest(documents=[*kept, *imported])
