from io import BytesIO
from zipfile import ZipFile

import pytest

from ragger.document_title import (
    document_title,
    heading_title,
    humanize_filename,
    is_filename_title,
)


def _docx_core(title: str) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(
            "docProps/core.xml",
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/'
            'package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{title}</dc:title></cp:coreProperties>",
        )
    return output.getvalue()


@pytest.mark.parametrize(
    ("filename", "body", "expected"),
    [
        ("slug.pdf", b"%PDF-1.4\n/Title (Czytelny regulamin)", "Czytelny regulamin"),
        ("slug.docx", _docx_core("Oferta konta"), "Oferta konta"),
        ("nazwa-pliku.pdf", b"%PDF-1.4", "Nazwa pliku"),
        ("bezpieczny.pdf", b"%PDF-1.4\n/Title (/sekret/path)", "Bezpieczny"),
    ],
)
def test_document_title_uses_safe_metadata_then_filename(filename, body, expected):
    assert document_title(filename, body) == expected


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        (
            "karta-kredytowa--regulamin-wydawania-karty.pdf",
            "Karta kredytowa — regulamin wydawania karty",
        ),
        ("oferta_konta-osobistego.docx", "Oferta konta osobistego"),
        ("Regulamin.pdf", "Regulamin"),
    ],
)
def test_filename_is_humanized_without_guessing_diacritics(filename, expected):
    assert humanize_filename(filename) == expected


def test_title_order_is_metadata_then_heading_then_filename():
    md = "# Tytuł z nagłówka\n\nTreść."
    with_meta = b"%PDF-1.4\n/Title (Z metadanych)"
    assert document_title("a-b.pdf", with_meta, md) == "Z metadanych"
    assert document_title("a-b.pdf", b"%PDF-1.4", md) == "Tytuł z nagłówka"
    assert document_title("a-b.pdf", b"%PDF-1.4", "Sama treść.") == "A b"


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("\n# **Regulamin karty**\n\ntekst", "Regulamin karty"),
        ("## Tytuł jako H2\n\n# Dalej", "Tytuł jako H2"),
        ("tekst\n\n## Podrozdział\n\n# Późniejszy H1", "Późniejszy H1"),
        ("### Zbyt głęboki\n\ntekst", None),
        ("# 2024\n", None),
        ("# " + "x" * 200, None),
        (None, None),
    ],
)
def test_heading_title_is_sensible_or_none(markdown, expected):
    assert heading_title(markdown) == expected


def test_is_filename_title_detects_raw_slug_only():
    assert is_filename_title("a-b", "a-b.pdf")
    assert not is_filename_title("A b", "a-b.pdf")
