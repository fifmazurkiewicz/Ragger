"""D-143: before/after chunk quality of a Qdrant collection (read-only).

    uv run python scripts/chunk_quality_report.py snapshot before.json
    ... reindex ...
    uv run python scripts/chunk_quality_report.py snapshot after.json
    uv run python scripts/chunk_quality_report.py compare before.json after.json

Counts chunks, chunks containing an image marker, image-only chunks, short chunks
(< MIN_WORD_CHARS word characters) and garbled chunks. Reads QDRANT_URL and
QDRANT_COLLECTION(_ALIAS) like the backend; stores counts and doc_ids only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from qdrant_client import QdrantClient

from ragger.config import Settings
from ragger.ingest.chunking import (
    IMAGE_MARKER_RE,
    MIN_WORD_CHARS,
    _word_chars,
    is_garbled,
    strip_image_markers,
)
from ragger.qdrant import COLLECTION

METRICS = ("chunks", "with_image", "image_only", "short", "garbled")


def classify(text: str) -> dict[str, bool]:
    return {
        "with_image": bool(IMAGE_MARKER_RE.search(text)),
        "image_only": not strip_image_markers(text).strip(),
        "short": _word_chars(strip_image_markers(text)) < MIN_WORD_CHARS,
        "garbled": is_garbled(text),
    }


def snapshot() -> dict[str, object]:
    settings = Settings()
    name = settings.qdrant_collection_alias or settings.qdrant_collection or COLLECTION
    client = QdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    counts = dict.fromkeys(METRICS, 0)
    docs: dict[str, set[str]] = {m: set() for m in METRICS[1:]}
    offset = None
    while True:
        points, offset = client.scroll(
            name, limit=256, offset=offset, with_payload=["text", "doc_id"]
        )
        for p in points:
            payload = p.payload or {}
            counts["chunks"] += 1
            for metric, hit in classify(str(payload.get("text", ""))).items():
                if hit:
                    counts[metric] += 1
                    docs[metric].add(str(payload.get("doc_id")))
        if offset is None:
            break
    return {
        "collection": name,
        **counts,
        "docs": {m: sorted(v) for m, v in docs.items()},
    }


def compare(before: dict[str, object], after: dict[str, object]) -> None:
    print(f"{'metric':<12}{'before':>8}{'after':>8}")
    for metric in METRICS:
        print(f"{metric:<12}{before[metric]!s:>8}{after[metric]!s:>8}")


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "snapshot":
        Path(argv[1]).write_text(json.dumps(snapshot(), indent=2))
        print(f"saved {argv[1]}")
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        compare(
            json.loads(Path(argv[1]).read_text()),
            json.loads(Path(argv[2]).read_text()),
        )
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
