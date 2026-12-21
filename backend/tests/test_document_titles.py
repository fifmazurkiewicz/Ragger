from io import BytesIO
from zipfile import ZipFile

import pytest

from ragger.document_title import document_title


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
        ("nazwa-pliku.pdf", b"%PDF-1.4", "nazwa-pliku"),
        ("bezpieczny.pdf", b"%PDF-1.4\n/Title (/sekret/path)", "bezpieczny"),
    ],
)
def test_document_title_uses_safe_metadata_then_filename(filename, body, expected):
    assert document_title(filename, body) == expected
