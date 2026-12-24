"""D-143: image markers, near-empty chunks and mojibake never reach the index."""

from __future__ import annotations

from uuid import UUID

from ragger.ingest.chunking import chunk_document, structural_chunks
from ragger.ingest.docling import IngestPdfResult, IngestTable

DOC_ID = UUID("6f3b2c5a-7d3e-4a1b-9c8d-2e1f0a9b8c7d")
BODY = "Opłata za prowadzenie rachunku wynosi dziesięć złotych miesięcznie."


def _chunks(md: str, tables: tuple[IngestTable, ...] = ()):
    pages = {1: md}
    return chunk_document(
        DOC_ID, IngestPdfResult(markdown=md, pages=pages, tables=tables), title="Doc"
    )


def test_image_only_block_is_not_a_chunk() -> None:
    report = _chunks(f"# T\n\n## S\n\n<!-- image -->\n\n{BODY}")
    assert [c.text for c in report.chunks] == [BODY]


def test_inline_image_marker_removed_and_blank_lines_normalised() -> None:
    md = f"# T\n\n## S\n\n{BODY} <!-- image -->\n\n\n\n<!-- image -->\n\n{BODY} Koniec."
    texts = [c.text for c in _chunks(md).chunks]
    assert all("image" not in t for t in texts)
    assert all("\n\n\n" not in t and "  " not in t for t in texts)


def test_marker_variants_removed() -> None:
    markers = (
        "<!--image-->\n\n<!-- Image placeholder -->\n\n"
        "![Image](data:image/png;base64,AAA)"
    )
    md = f"# T\n\n## S\n\n{markers}\n\n{BODY}"
    assert [c.text for c in _chunks(md).chunks] == [BODY]


def test_table_chunk_has_no_marker() -> None:
    table = "| A | B |\n|---|---|\n| <!-- image --> | wartość numer jeden |"
    md = f"# T\n\n## S\n\n{table}"
    chunks = _chunks(
        md, (IngestTable(index=0, page=1, page_end=None, markdown=table),)
    ).chunks
    assert chunks and all("<!--" not in c.text for c in chunks)


def test_short_label_merges_into_following_table() -> None:
    table = "| Usługa | Opłata |\n|---|---|\n| Przelew krajowy | 5 zł miesięcznie |"
    md = f"# T\n\n## S\n\nTabela nr 2\n\n{table}"
    chunks = _chunks(
        md, (IngestTable(index=0, page=1, page_end=None, markdown=table),)
    ).chunks
    assert len(chunks) == 1
    assert chunks[0].kind == "table"
    assert chunks[0].text.startswith("Tabela nr 2\n\n| Usługa")


def test_short_chunk_does_not_cross_sections() -> None:
    md = f"# T\n\n## A\n\n{BODY}\n\n## B\n\n(skreślony)\n\n## C\n\n{BODY} Dalej."
    texts = [c.text for c in _chunks(md).chunks]
    assert texts == [BODY, "(skreślony)", f"{BODY} Dalej."]  # kept, not lost


def test_trailing_short_chunk_joins_previous_in_same_section() -> None:
    md = f"# T\n\n## A\n\n{BODY}\n\n| x |\n\n§ 6"
    chunks = _chunks(md).chunks
    assert len(chunks) == 1
    assert chunks[0].text.endswith("§ 6")


def test_garbled_chunk_dropped_and_reported_with_page() -> None:
    garbage = "\ufffd \ufffd\ufffd \ufffd\ufffd\ufffd"
    report = _chunks(f"# T\n\n## S\n\n{BODY}\n\n{garbage}\n\n{BODY} Jeszcze raz.")
    assert all("\ufffd" not in c.text for c in report.chunks)
    assert len(report.chunks) == 1
    assert BODY in report.chunks[0].text
    assert "Jeszcze raz" in report.chunks[0].text
    assert len(report.warnings) == 1
    assert report.warnings[0].startswith("garbled_chunks_dropped:count=1:pages=")


def test_clean_document_unchanged_and_no_warnings() -> None:
    report = _chunks(f"# T\n\n## S\n\n{BODY}")
    assert [c.text for c in report.chunks] == [BODY]
    assert report.warnings == ()


def test_structural_chunks_wrapper_matches_report() -> None:
    md = f"# T\n\n## S\n\n<!-- image -->\n\n{BODY}"
    ingested = IngestPdfResult(markdown=md, pages={1: md}, tables=())
    assert (
        structural_chunks(DOC_ID, ingested, title="Doc")
        == chunk_document(DOC_ID, ingested, title="Doc").chunks
    )
