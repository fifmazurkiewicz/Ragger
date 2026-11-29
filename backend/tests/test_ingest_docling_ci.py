"""ING-02 w CI: syntetyczny PDF bez korpusu PKO (REV-05)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("ragger_docling")

from ragger.config import Settings
from ragger.ingest import ingest_pdf

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ingest-ci.pdf"


def test_ingest_pdf_fixture_heading_and_table() -> None:
    result = ingest_pdf(FIXTURE)
    assert "Instrukcja testowa" in result.markdown
    in_table = any("wartosc-1" in t.markdown for t in result.tables)
    assert in_table or "wartosc-1" in result.markdown
    assert result.pages
    assert all(t.page >= 1 for t in result.tables)


def test_ingest_pdf_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        ingest_pdf(Path("/nonexistent/ingest-ci.pdf"))


def test_corrupt_minimal_pdf_fails_ingest(tmp_path: Path) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4\n% corrupt payload\nnot valid structure\n")
    with pytest.raises((RuntimeError, ValueError, OSError)):
        ingest_pdf(broken)


def test_settings_ragger_data_dir_from_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    settings = Settings()
    assert settings.ragger_data_dir == tmp_path
    assert settings.pdfs_dir() == tmp_path / "pdfs"
