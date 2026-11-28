"""Import of the download agent's manifest (dane/<Bank>/manifest.yaml format)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
import yaml

from ragger_bench.cli import main
from ragger_bench.importer import parse_polish_date
from ragger_bench.store import Paths, load_manifest

SHA = "a" * 64


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("11 września 2026", dt.date(2026, 9, 11)),
        ("1 wrzesnia 2024", dt.date(2024, 9, 1)),
        ("06.03.2026", dt.date(2026, 3, 6)),
        ("20 października 2026 r.", dt.date(2026, 10, 20)),
        ("31 lutego 2026", None),
        ("od zaraz", None),
        (None, None),
    ],
)
def test_polish_effective_dates(text: str | None, expected: dt.date | None) -> None:
    assert parse_polish_date(text) == expected


def write_download_manifest(root: Path) -> Path:
    src = root / "dane" / "manifest.yaml"
    src.parent.mkdir(parents=True)
    src.write_text(
        yaml.safe_dump(
            {
                "bank": "PKO Bank Polski",
                "documents": [
                    {
                        "file": "toip/01-postanowienia-ogolne.pdf",
                        "title": "Postanowienia ogólne",
                        "area": "toip",
                        "pages": 2,
                        "effective_from": "11 września 2026",
                        "url": "https://www.pkobp.pl/a.pdf",
                        "sha256": SHA,
                    },
                    {
                        "file": "produkty/karty/regulamin-kart.pdf",
                        "title": "Regulamin kart kredytowych",
                        "area": "produkty/karty",
                        "pages": 20,
                        "effective_from": None,
                        "url": "https://www.pkobp.pl/b.pdf",
                        "sha256": SHA,
                    },
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    return src


def test_import_builds_bench_manifest_pointing_at_downloaded_pdfs(tmp_path: Path) -> None:
    paths = Paths(tmp_path / "bench")
    paths.corpus_dir.mkdir(parents=True)
    src = write_download_manifest(tmp_path)
    assert main(["--root", str(paths.root), "import", str(src), "--bank-id", "pko"]) == 0
    docs = {d.id: d for d in load_manifest(paths.manifest).documents}
    toip = docs["pko-toip-01-postanowienia-ogolne"]
    assert (paths.corpus_dir / toip.file).resolve() == (
        src.parent / "toip/01-postanowienia-ogolne.pdf"
    ).resolve()
    assert (toip.type, toip.version_date, toip.bank) == ("toip", dt.date(2026, 9, 11), "pko")
    reg = docs["pko-produkty-karty-regulamin-kart"]
    assert (reg.type, reg.version_date) == ("regulamin", None)


def test_reimport_replaces_bank_and_keeps_other_banks(tmp_path: Path) -> None:
    paths = Paths(tmp_path / "bench")
    paths.corpus_dir.mkdir(parents=True)
    other = {
        "id": "ing-toip",
        "file": "pdf/ing.pdf",
        "url": "https://ing.pl/x",
        "bank": "ing",
        "type": "toip",
        "sha256": SHA,
        "pages": 3,
    }
    paths.manifest.write_text(yaml.safe_dump({"documents": [other]}), encoding="utf-8")
    src = write_download_manifest(tmp_path)
    for _ in range(2):
        assert main(["--root", str(paths.root), "import", str(src), "--bank-id", "pko"]) == 0
    banks = [d.bank for d in load_manifest(paths.manifest).documents]
    assert banks.count("ing") == 1 and banks.count("pko") == 2
