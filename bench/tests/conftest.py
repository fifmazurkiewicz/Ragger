from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

from ragger_bench.models import ManifestEntry
from ragger_bench.store import Paths, load_manifest
from ragger_bench.validate import PageCache

# Page texts shaped like Docling markdown: tables with pipes, prose with line-break hyphens.
ING_P1 = """## Opłaty za karty

| Lp. | Tytuł opłaty | Konto Direct |
|-----|--------------|--------------|
| 1. | Wypłata gotówki z bankomatu za granicą | 3% wartości, min. 10 zł |
| 2. | Wydanie karty | 0 zł |
| 3. | Zastrzeżenie karty | 0 zł |
"""
ING_P2 = (
    "Bank realizuje przelew natychmiastowy w ciągu kilku sekund. Reklamację można złożyć "
    "w placówce, przez infolinię albo w bankowości elektronicznej; Bank rozpatruje ją w ter-\n"
    "minie 15 dni roboczych od dnia otrzymania. " * 3
)
MBANK_P1 = """| Usługa | Opłata |
|---|---|
| Wypłata gotówki z bankomatu za granicą | 2% min. 5 zł |
| Prowadzenie rachunku | 0 zł |
| Przelew natychmiastowy | 5 zł |
"""


@dataclass
class Corpus:
    paths: Paths

    @property
    def refs(self) -> dict[str, ManifestEntry]:
        return load_manifest(self.paths.manifest).by_ref()

    @property
    def docs(self) -> list[ManifestEntry]:
        return load_manifest(self.paths.manifest).documents

    @property
    def pages(self) -> PageCache:
        return PageCache(self.paths.pages_dir)

    def write_golden(self, cases: list[dict[str, Any]], name: str = "golden.yaml") -> Path:
        path = self.paths.root / "golden" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump({"cases": cases}, allow_unicode=True), encoding="utf-8")
        return path


def _entry(doc_id: str, bank: str, doc_type: str, pages: int) -> dict[str, Any]:
    return {
        "id": doc_id,
        "file": f"pdf/{doc_id}.pdf",
        "url": f"https://example.invalid/{doc_id}.pdf",
        "bank": bank,
        "type": doc_type,
        "version_date": "2026-11-22",
        "sha256": "0" * 64,
        "pages": pages,
    }


_REAL_CONNECT = socket.socket.connect


def _localhost_connect(self: socket.socket, address: tuple[object, ...] | str) -> None:
    if isinstance(address, tuple) and len(address) >= 1:
        host = address[0]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError(f"Połączenie sieciowe zablokowane w testach bench: {host!r}")
    return _REAL_CONNECT(self, address)


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bench tests must not call paid or external APIs (QA-22)."""
    monkeypatch.setattr(socket.socket, "connect", _localhost_connect)


MINIMAL_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def corpus(tmp_path: Path) -> Corpus:
    paths = Paths(tmp_path)
    paths.manifest.parent.mkdir(parents=True)
    manifest = {
        "documents": [
            _entry("ing-toip", "ing", "toip", 3),
            _entry("mbank-fid", "mbank", "fid", 1),
        ]
    }
    paths.manifest.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    pdf_dir = paths.corpus_dir / "pdf"
    pdf_dir.mkdir(parents=True)
    for doc_id in ("ing-toip", "mbank-fid"):
        (pdf_dir / f"{doc_id}.pdf").write_bytes(MINIMAL_PDF)
    paths.pages_dir.mkdir(parents=True)
    pages = {
        "ing-toip": {"1": ING_P1, "2": ING_P2, "3": ""},
        "mbank-fid": {"1": MBANK_P1},
    }
    for doc, content in pages.items():
        (paths.pages_dir / f"{doc}.json").write_text(json.dumps(content), encoding="utf-8")
    return Corpus(paths)


def lookup_case(**overrides: Any) -> dict[str, Any]:
    case: dict[str, Any] = {
        "id": "fees-atm-abroad-001",
        "query": "Ile kosztuje wypłata z bankomatu za granicą kartą debetową w ING?",
        "kind": "table_lookup",
        "expected_evidence": [
            {"doc": "ing-toip", "page": 1, "quote": "Wypłata gotówki z bankomatu za granicą"}
        ],
        "expected_facts": ["3% wartości", "min. 10 zł"],
        "reference_answer": "3% wartości wypłaty, nie mniej niż 10 zł.",
    }
    case.update(overrides)
    return case


def abstain_case(**overrides: Any) -> dict[str, Any]:
    case: dict[str, Any] = {
        "id": "abstain-001",
        "query": "Jakie jest oprocentowanie lokaty w Banku Pekao?",
        "kind": "abstain",
        "must_abstain": True,
        "reference_answer": "Korpus nie zawiera dokumentów Pekao.",
    }
    case.update(overrides)
    return case
