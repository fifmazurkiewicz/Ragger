"""Safe, best-effort display titles from document metadata."""

from __future__ import annotations

import re
import zipfile
from io import BytesIO
from pathlib import PurePath
from xml.etree import ElementTree

_PDF_TITLE = re.compile(rb"/Title\s*(\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]+>)")
_DC_TITLE = "{http://purl.org/dc/elements/1.1/}title"


_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_MAX_HEADING_TITLE = 160


def document_title(filename: str, body: bytes, markdown: str | None = None) -> str:
    """Title order: file metadata, first document heading, humanized file name."""
    raw = _docx_title(body) if filename.lower().endswith(".docx") else _pdf_title(body)
    return _safe_title(raw) or heading_title(markdown) or humanize_filename(filename)


def humanize_filename(filename: str) -> str:
    """`a-b--c.pdf` -> `A b — c`. Diacritics are lost in slugs, so none are guessed."""
    stem = PurePath(filename).stem or filename
    text = " ".join(
        stem.replace("--", " — ").replace("_", " ").replace("-", " ").split()
    )
    text = text.strip(" —")
    return (text[:1].upper() + text[1:]) if text else filename


def is_filename_title(title: str, filename: str) -> bool:
    """True when `title` is just the raw (slug) file name stem."""
    return title in (PurePath(filename).stem, filename)


def heading_title(markdown: str | None) -> str | None:
    """First H1 (or an H2 opening the document) as a safe, sensible title."""
    if not markdown:
        return None
    first = True
    for line in markdown.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _HEADING.match(line)
        level = len(match.group(1)) if match else 0
        if match and (level == 1 or (level == 2 and first)):
            title = _safe_title(match.group(2).replace("*", "").replace("\\", ""))
            if (
                title
                and len(title) <= _MAX_HEADING_TITLE
                and any(c.isalpha() for c in title)
            ):
                return title
        first = False
    return None


def _docx_title(body: bytes) -> str | None:
    try:
        with zipfile.ZipFile(BytesIO(body)) as archive:
            root = ElementTree.fromstring(archive.read("docProps/core.xml"))
    except (KeyError, OSError, ElementTree.ParseError, zipfile.BadZipFile):
        return None
    node = root.find(_DC_TITLE)
    return node.text if node is not None else None


def _pdf_title(body: bytes) -> str | None:
    match = _PDF_TITLE.search(body)
    if match is None:
        return None
    value = match.group(1)
    try:
        if value.startswith(b"<"):
            raw = bytes.fromhex(re.sub(rb"\s+", b"", value[1:-1]).decode("ascii"))
            if raw.startswith((b"\xfe\xff", b"\xff\xfe")):
                return raw.decode("utf-16")
            return raw.decode("utf-8")
        return re.sub(rb"\\([()\\])", rb"\1", value[1:-1]).decode("utf-8")
    except (UnicodeDecodeError, ValueError):
        return None


def _safe_title(value: str | None) -> str | None:
    if value is None:
        return None
    title = " ".join(value.split()).strip()
    if not title or len(title) > 300 or any(ord(char) < 32 for char in title):
        return None
    if "/" in title or "\\" in title:
        return None
    return title
