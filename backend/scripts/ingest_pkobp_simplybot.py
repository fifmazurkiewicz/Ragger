"""Queue local PKO BP PDFs for the SimplyBot group.

Dry-run by default. Set SIMPLYBOT_INGEST_API_KEY to a write key scoped to
the simplybot group and pass --execute to send files to POST /v1/documents.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

import httpx


def _batches(paths: list[Path], size: int):
    for offset in range(0, len(paths), size):
        yield paths[offset : offset + size]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing PKO BP PDFs")
    parser.add_argument(
        "--url", default=os.environ.get("RAGGER_URL", "http://127.0.0.1:8000")
    )
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument(
        "--execute", action="store_true", help="upload (default: list only)"
    )
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")
    if not args.directory.is_dir():
        parser.error("directory does not exist")

    paths = sorted(
        path
        for path in args.directory.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdf"
    )
    if not paths:
        print("no PDF files found", file=sys.stderr)
        return 2
    for path in paths:
        with path.open("rb") as pdf:
            if pdf.read(5) != b"%PDF-":
                print(f"not a PDF: {path.name}", file=sys.stderr)
                return 2

    batch_count = (len(paths) + args.batch_size - 1) // args.batch_size
    print(f"pdfs={len(paths)} batches={batch_count}")
    if not args.execute:
        print("dry-run; pass --execute to upload")
        return 0

    key = os.environ.get("SIMPLYBOT_INGEST_API_KEY", "")
    if not key:
        print(
            "set SIMPLYBOT_INGEST_API_KEY locally (write key scoped to simplybot)",
            file=sys.stderr,
        )
        return 2

    failed = False
    with httpx.Client(
        base_url=args.url.rstrip("/"),
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        timeout=120,
    ) as client:
        for index, batch in enumerate(_batches(paths, args.batch_size), start=1):
            digest = hashlib.sha256()
            files = []
            try:
                for path in batch:
                    body = path.read_bytes()
                    digest.update(path.name.encode("utf-8"))
                    digest.update(b"\0")
                    digest.update(hashlib.sha256(body).digest())
                    files.append(("files[]", (path.name, body, "application/pdf")))
                response = client.post(
                    "/v1/documents",
                    files=files,
                    headers={"Idempotency-Key": f"pkobp-{digest.hexdigest()}"},
                )
            except httpx.HTTPError as exc:
                print(
                    f"batch={index} request failed: {type(exc).__name__}",
                    file=sys.stderr,
                )
                failed = True
                continue

            if response.status_code != 202:
                print(f"batch={index} http={response.status_code}", file=sys.stderr)
                failed = True
                continue
            items = response.json().get("items", [])
            if len(items) != len(batch):
                print(f"batch={index} unexpected item count", file=sys.stderr)
                failed = True
            for item in items:
                status = item.get("status")
                filename = item.get("filename")
                doc_id = item.get("doc_id", "-")
                print(f"batch={index} file={filename} status={status} doc_id={doc_id}")
                failed |= status not in {"queued", "unchanged"}

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
