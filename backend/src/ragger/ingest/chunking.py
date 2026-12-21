"""ING-03: strukturalne chunkowanie wyniku ``ingest_pdf`` (sekcje, tabele, metadane)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid5

from ragger.contracts.chunks import Chunk

from .docling import IngestPdfResult

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")

# D-78: sekcja tekstowa ≤1500; duże tabele dzielone wierszami (powtórzone nagłówki).
MAX_TEXT_CHARS = 1500
MAX_TABLE_CHARS = 8000

_CHUNK_NS = UUID("6ba7b811-9dad-11d1-80b4-00c04fd42983")


class ChunkingError(Exception):
    """Bezpieczny kod błędu dla statusu joba (bez treści wyjątku w API)."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class _HeadingBlock:
    level: int
    text: str


@dataclass(frozen=True, slots=True)
class _TextBlock:
    text: str


@dataclass(frozen=True, slots=True)
class _TableBlock:
    ordinal: int


_MarkdownBlock = _HeadingBlock | _TextBlock | _TableBlock


def _normalize_docling_markdown(markdown: str) -> str:
    """Split single-line Docling output where a heading and table share one row."""
    out: list[str] = []
    for line in markdown.splitlines():
        match = HEADING_RE.match(line)
        if match and "|" in match.group(2):
            level = len(match.group(1))
            rest = match.group(2).strip()
            title_raw, _, tail = rest.partition("|")
            title = title_raw.strip().lstrip("#").strip()
            if title:
                out.append(f"{'#' * level} {title}")
            if tail.strip():
                out.append(tail if tail.startswith("|") else f"|{tail}")
            continue
        out.append(line)
    return "\n".join(out)


def structural_chunks(
    doc_id: UUID,
    ingested: IngestPdfResult,
    *,
    title: str | None = None,
    group_ids: tuple[str, ...] = (),
    max_text_chars: int = MAX_TEXT_CHARS,
) -> tuple[Chunk, ...]:
    """Buduje chunki tekstowe i tabelaryczne w kolejności dokumentu."""
    markdown = _normalize_docling_markdown(ingested.markdown)
    derived_title = title is None
    doc_title = _sanitize_title(title or _extract_title(markdown))
    chunks: list[Chunk] = []
    ordinal = 0
    page_cursor = 1

    heading_stack: list[tuple[int, str]] = []
    title_heading_consumed = False
    section_path: str | None = None

    def append_chunk(
        *,
        kind: Literal["text", "table"],
        text: str,
        page: int | None,
        page_end: int | None,
        section: str | None,
    ) -> None:
        nonlocal ordinal
        body = text.strip()
        if not body:
            return
        content_hash = hashlib.sha256(body.encode()).hexdigest()
        chunk_id = uuid5(_CHUNK_NS, f"{doc_id}:{ordinal}:{content_hash}")
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                doc_id=doc_id,
                title=doc_title,
                page=page,
                page_end=page_end,
                section=section,
                path=doc_title if section is None else f"{doc_title} › {section}",
                kind=kind,
                text=body,
                content_hash=content_hash,
                owner_id="local",
                group_ids=group_ids,
            )
        )
        ordinal += 1

    for block in _iter_blocks(markdown):
        if isinstance(block, _HeadingBlock):
            if derived_title and not title_heading_consumed:
                title_heading_consumed = True
                continue
            while heading_stack and heading_stack[-1][0] >= block.level:
                heading_stack.pop()
            heading_stack.append((block.level, block.text))
            section_path = " › ".join(t for _, t in heading_stack) or None
            continue

        section = section_path

        if isinstance(block, _TextBlock):
            for piece in _split_text(block.text, max_text_chars):
                page: int | None
                if ingested.pages:
                    page, page_end, page_cursor = _page_span(
                        piece, ingested.pages, cursor=page_cursor
                    )
                else:
                    page, page_end = None, None  # DOCX: no page model
                append_chunk(
                    kind="text",
                    text=piece,
                    page=page,
                    page_end=page_end,
                    section=section,
                )
            continue

        if block.ordinal >= len(ingested.tables):
            raise ChunkingError("table_markdown_mismatch")
        table = ingested.tables[block.ordinal]
        for piece in _split_table(table.markdown, MAX_TABLE_CHARS):
            append_chunk(
                kind="table",
                text=piece,
                page=table.page,
                page_end=table.page_end,
                section=section,
            )

    return tuple(chunks)


def _sanitize_title(title: str) -> str:
    cleaned = title.replace("\\", "").strip()
    if not cleaned:
        raise ChunkingError("empty_text_layer")
    return cleaned[:200]


def _extract_title(markdown: str) -> str:
    for line in markdown.splitlines():
        match = HEADING_RE.match(line)
        if match:
            return match.group(2).strip()
    stripped = markdown.strip()
    if not stripped:
        raise ChunkingError("empty_text_layer")
    return stripped.splitlines()[0][:200].strip()


def _iter_blocks(markdown: str) -> Iterator[_MarkdownBlock]:
    lines = markdown.splitlines()
    i = 0
    table_index = 0
    while i < len(lines):
        line = lines[i]
        match = HEADING_RE.match(line)
        if match:
            yield _HeadingBlock(
                level=len(match.group(1)),
                text=match.group(2).strip(),
            )
            i += 1
            continue

        if line.strip().startswith("|"):
            block: list[str] = []
            while i < len(lines):
                stripped = lines[i].strip()
                if not stripped:
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and lines[j].strip().startswith("|"):
                        i += 1
                        break
                    i += 1
                    continue
                if not stripped.startswith("|"):
                    break
                block.append(lines[i].rstrip())
                i += 1
            if block and any(TABLE_SEP_RE.match(ln.strip()) for ln in block):
                yield _TableBlock(ordinal=table_index)
                table_index += 1
                continue
            if block:
                yield _TextBlock(text="\n".join(block))
                continue

        if not line.strip():
            i += 1
            continue

        block = []
        while i < len(lines):
            if HEADING_RE.match(lines[i]) or lines[i].strip().startswith("|"):
                break
            block.append(lines[i])
            i += 1
        text = "\n".join(block).strip()
        if text:
            yield _TextBlock(text=text)


def _split_text(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    paragraphs = re.split(r"\n\s*\n", text)
    out: list[str] = []
    current: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if current:
            out.append("\n\n".join(current))
            current = []
            current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        addition = len(para) + (2 if current else 0)
        if current and current_len + addition > max_chars:
            flush()
        if len(para) > max_chars:
            flush()
            for line in para.splitlines():
                line = line.strip()
                if not line:
                    continue
                if len(line) > max_chars:
                    start = 0
                    while start < len(line):
                        out.append(line[start : start + max_chars])
                        start += max_chars
                elif current and current_len + len(line) + 1 > max_chars:
                    flush()
                    current = [line]
                    current_len = len(line)
                else:
                    current.append(line)
                    current_len += len(line) + (1 if current_len else 0)
            flush()
            continue
        current.append(para)
        current_len += addition

    flush()
    return out or [text[:max_chars]]


def _split_table(markdown: str, max_chars: int) -> list[str]:
    body = markdown.strip()
    if not body:
        return []
    if len(body) <= max_chars:
        return [body]

    lines = body.splitlines()
    sep_idx = next(
        (i for i, line in enumerate(lines) if TABLE_SEP_RE.match(line.strip())),
        None,
    )
    if sep_idx is None:
        return _split_text(body, max_chars)

    header = lines[: sep_idx + 1]
    rows = lines[sep_idx + 1 :]
    header_block = "\n".join(header)
    chunks: list[str] = []
    current_rows: list[str] = []
    current_len = len(header_block) + 1

    def flush() -> None:
        nonlocal current_rows, current_len
        if not current_rows:
            return
        chunks.append("\n".join([*header, *current_rows]))
        current_rows = []
        current_len = len(header_block) + 1

    for row in rows:
        row_len = len(row) + 1
        if current_rows and current_len + row_len > max_chars:
            flush()
        current_rows.append(row)
        current_len += row_len

    flush()
    return chunks or [body]


def _page_span(
    text: str,
    pages: Mapping[int, str],
    *,
    cursor: int,
) -> tuple[int, int | None, int]:
    if not pages:
        return 1, None, cursor

    page_nos = sorted(pages)
    start_idx = next(
        (i for i, p in enumerate(page_nos) if p >= cursor),
        len(page_nos) - 1,
    )

    # Każda linia wskazuje strony, na których występuje (od kursora wzwyż).
    # Linia tylko na jednej stronie jest dowodem; linia powtarzająca się (stopka,
    # bieżący nagłówek) jest niejednoznaczna i nie może rozciągać źródła na
    # odległe strony: dopasowujemy ją do najbliższego dowodu.
    candidates: list[list[int]] = []
    line_cursor = page_nos[start_idx]
    for line in text.splitlines():
        needle = line.strip()
        if len(needle) < 12:
            continue
        found = [n for n in page_nos if n >= line_cursor and needle in pages[n]]
        if not found:
            continue
        candidates.append(found)
        if len(found) == 1:
            line_cursor = found[0]

    hits: list[int] = []
    for idx, found in enumerate(candidates):
        if len(found) == 1:
            hits.append(found[0])
            continue
        anchor = next((c[0] for c in candidates[idx + 1 :] if len(c) == 1), None)
        pool = [n for n in found if anchor is None or n <= anchor]
        if not pool:
            continue
        pick = pool[0]
        if anchor is not None and anchor - pick > 1:
            pick = pool[-1]
        hits.append(pick)

    if not hits:
        fallback = cursor if cursor in pages else page_nos[start_idx]
        return fallback, None, fallback

    first, last = min(hits), max(hits)
    page = hits[0]
    page_end = last if last > first else None
    return page, page_end, last
