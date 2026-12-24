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

# D-143: Docling image placeholders never reach embeddings or the index.
IMAGE_MARKER_RE = re.compile(
    r"<!--\s*(?:image|picture|figure)[^>]*?-->|!\[(?:image|picture)?\]\((?:data:|image)[^)]*\)",
    re.IGNORECASE,
)
# A chunk with fewer word characters is context, not content (e.g. "§ 6").
MIN_WORD_CHARS = 20
# Share of U+FFFD / non-printable characters above which a chunk is mojibake.
GARBLE_RATIO = 0.2
# D-144: re-parse a PDF with OCR of broken pages when the garbled paragraphs the chunker
# dropped reach both an absolute floor (a stray U+FFFD in a footer must not trigger OCR,
# which costs minutes) and a share of all paragraphs (the three PKO regulations that
# motivated it lost 73%, 44% and 21% of their chunks).
OCR_REPAIR_MIN_DROPPED = 10
OCR_REPAIR_MIN_SHARE = 0.10

_CHUNK_NS = UUID("6ba7b811-9dad-11d1-80b4-00c04fd42983")


class ChunkingError(Exception):
    """Bezpieczny kod błędu dla statusu joba (bez treści wyjątku w API)."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class ChunkingReport:
    """Chunks plus ingest-report warnings (D-143)."""

    chunks: tuple[Chunk, ...]
    warnings: tuple[str, ...] = ()
    garbled_dropped: int = 0
    paragraphs_kept: int = 0

    def ocr_repair_reason(self, *, force: bool = False) -> str | None:
        """Why OCR of broken pages is warranted (None when the text layer is fine).

        ``force`` skips the thresholds (the stats are still reported).
        """
        total = self.garbled_dropped + self.paragraphs_kept
        share = self.garbled_dropped / total if total else 0.0
        if not force and (
            self.garbled_dropped < OCR_REPAIR_MIN_DROPPED
            or not total
            or share < OCR_REPAIR_MIN_SHARE
        ):
            return None
        return f"garbled_paragraphs={self.garbled_dropped}/{total}:share={share:.0%}"


@dataclass(slots=True)
class _Pending:
    kind: Literal["text", "table"]
    text: str
    page: int | None
    page_end: int | None
    section: str | None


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


def strip_image_markers(text: str) -> str:
    """Remove image placeholders and normalise the blank lines they leave behind."""
    if not IMAGE_MARKER_RE.search(text):
        return text
    lines: list[str] = []
    for line in text.splitlines():
        if IMAGE_MARKER_RE.search(line):
            line = IMAGE_MARKER_RE.sub("", line)
            if not line.lstrip().startswith("|"):
                line = re.sub(r"[ \t]{2,}", " ", line).strip()
        lines.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def is_garbled(text: str) -> bool:
    """True when U+FFFD or non-printable characters dominate (broken font encoding)."""
    visible = [c for c in text if not c.isspace()]
    if not visible:
        return False
    bad = sum(1 for c in visible if c == "\ufffd" or not c.isprintable())
    return bad / len(visible) > GARBLE_RATIO


def _word_chars(text: str) -> int:
    return sum(1 for c in text if c.isalnum())


def _merge_short(items: list[_Pending]) -> list[_Pending]:
    """Fold near-empty chunks into the next chunk of the section (else previous)."""
    out: list[_Pending] = []
    carry: _Pending | None = None
    for item in items:
        if carry is not None:
            if carry.section == item.section:
                item.text = f"{carry.text}\n\n{item.text}"
                item.page = carry.page if carry.page is not None else item.page
            else:
                _attach_to_previous(out, carry)
            carry = None
        if item.kind == "text" and _word_chars(item.text) < MIN_WORD_CHARS:
            carry = item
            continue
        out.append(item)
    if carry is not None:
        _attach_to_previous(out, carry)
    return out


def _attach_to_previous(out: list[_Pending], short: _Pending) -> None:
    if out and out[-1].section == short.section:
        out[-1].text = f"{out[-1].text}\n\n{short.text}"
    else:
        out.append(short)  # nothing to join: keep rather than lose the text


def structural_chunks(
    doc_id: UUID,
    ingested: IngestPdfResult,
    *,
    title: str | None = None,
    group_ids: tuple[str, ...] = (),
    max_text_chars: int = MAX_TEXT_CHARS,
) -> tuple[Chunk, ...]:
    """Buduje chunki tekstowe i tabelaryczne w kolejności dokumentu."""
    return chunk_document(
        doc_id,
        ingested,
        title=title,
        group_ids=group_ids,
        max_text_chars=max_text_chars,
    ).chunks


def chunk_document(
    doc_id: UUID,
    ingested: IngestPdfResult,
    *,
    title: str | None = None,
    group_ids: tuple[str, ...] = (),
    max_text_chars: int = MAX_TEXT_CHARS,
) -> ChunkingReport:
    """Jak ``structural_chunks`` + czyszczenie (D-143) i ostrzeżenia do raportu."""
    markdown = _normalize_docling_markdown(strip_image_markers(ingested.markdown))
    derived_title = title is None
    doc_title = _sanitize_title(title or _extract_title(markdown))
    pending: list[_Pending] = []
    garbled_pages: list[int] = []
    kept_paragraphs = 0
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
        nonlocal kept_paragraphs
        body = strip_image_markers(text).strip()
        if not body:
            return
        paragraphs = re.split(r"\n\s*\n", body)
        kept = [para for para in paragraphs if not is_garbled(para)]
        garbled_pages.extend([page or 0] * (len(paragraphs) - len(kept)))
        kept_paragraphs += len(kept)
        body = "\n\n".join(kept).strip()
        if not body:
            return
        pending.append(_Pending(kind, body, page, page_end, section))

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

    chunks: list[Chunk] = []
    for ordinal, item in enumerate(_merge_short(pending)):
        content_hash = hashlib.sha256(item.text.encode()).hexdigest()
        chunks.append(
            Chunk(
                chunk_id=uuid5(_CHUNK_NS, f"{doc_id}:{ordinal}:{content_hash}"),
                doc_id=doc_id,
                title=doc_title,
                page=item.page,
                page_end=item.page_end,
                section=item.section,
                path=doc_title
                if item.section is None
                else f"{doc_title} › {item.section}",
                kind=item.kind,
                text=item.text,
                content_hash=content_hash,
                owner_id="local",
                group_ids=group_ids,
            )
        )
    warnings: list[str] = []
    if garbled_pages:
        pages = sorted(set(garbled_pages))
        labels = ",".join(str(p) if p else "?" for p in pages[:8])
        suffix = "…" if len(pages) > 8 else ""
        warnings.append(
            f"garbled_chunks_dropped:count={len(garbled_pages)}:pages={labels}{suffix}"
        )
    return ChunkingReport(
        tuple(chunks), tuple(warnings), len(garbled_pages), kept_paragraphs
    )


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
