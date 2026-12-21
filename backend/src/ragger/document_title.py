"""Safe, best-effort display titles from document metadata."""

from __future__ import annotations

import re
import zipfile
from io import BytesIO
from pathlib import PurePath
from xml.etree import ElementTree

_PDF_TITLE = re.compile(rb"/Title\s*(\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]+>)")
_DC_TITLE = "{http://purl.org/dc/elements/1.1/}title"


def document_title(filename: str, body: bytes) -> str:
    fallback = PurePath(filename).stem or filename
    raw = _docx_title(body) if filename.lower().endswith(".docx") else _pdf_title(body)
    return _safe_title(raw) or fallback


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
