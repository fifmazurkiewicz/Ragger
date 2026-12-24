"""D-143: re-ingest every live document of one group with the cleaned chunker.

    uv run python scripts/reindex_group.py --group pko            # dry run (default)
    uv run python scripts/reindex_group.py --group pko --apply    # really reindexes
    uv run python scripts/reindex_group.py --doc-id <uuid> --doc-id <uuid> --apply
                                                                  # only these documents
    uv run python scripts/reindex_group.py --doc-id <uuid> --force-ocr --apply
                                                      # OCR below the D-144 threshold

Uses the normal ingest worker on the stored source files, so doc_id, title,
group_ids and metadata (e.g. source_url) are kept; only chunks are replaced
(old chunks are deleted right before the new ones are written). Costs one
embedding batch per document. Point RAGGER_DATA_DIR / QDRANT_URL at the instance
to reindex; never run it against a shared instance without the owner's go-ahead.
Prints doc_ids and counts only, never document text or keys.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime
from uuid import UUID, uuid4

from qdrant_client import AsyncQdrantClient

from ragger.config import Settings
from ragger.db.store import LOCAL_OWNER, IngestStore
from ragger.ingest.hub import JobEventHub
from ragger.ingest.worker import IngestWorker
from ragger.main import _build_chunk_indexer
from ragger.warmup import shared_http_client

_DONE = {"completed", "failed"}


async def run(
    group: str,
    apply: bool,
    doc_ids: list[UUID] | None = None,
    force_ocr: bool = False,
) -> int:
    settings = Settings()
    store = IngestStore(settings.sqlite_path())
    docs = []
    # --doc-id wins over --group; unknown / deleted ids are reported, not fatal.
    for doc_id in doc_ids or store.document_ids_for_group(group):
        doc = store.get_document(doc_id, LOCAL_OWNER)
        if doc is None and doc_ids:
            print(f"skip doc_id={doc_id} reason=not_found")
        if doc is not None and doc.deleted_at is None:
            if (settings.ragger_data_dir / doc.storage_key).is_file():
                docs.append(doc)
            else:
                print(f"skip doc_id={doc_id} reason=source_file_missing")
    scope = f"doc_ids={len(doc_ids)}" if doc_ids else f"group={group}"
    print(f"{scope} documents={len(docs)} apply={apply} force_ocr={force_ocr}")
    if not apply or not docs:
        return 0

    http = shared_http_client()
    qdrant = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    indexer, ready, _ = await _build_chunk_indexer(settings, http, qdrant)
    if not ready:
        print("index_unavailable", file=sys.stderr)
        return 1
    worker = IngestWorker(
        store=store, settings=settings, indexer=indexer, hub=JobEventHub()
    )
    worker.start()
    jobs: dict[UUID, UUID] = {}
    batch = uuid4()
    for doc in docs:
        job_id = uuid4()
        store.queue_document_version(
            doc_id=doc.doc_id,
            job_id=job_id,
            batch_id=batch,
            filename=doc.filename,
            title=doc.title,  # unchanged: keeps the curated title
            content_hash=doc.content_hash,
            created_at=datetime.now(UTC),
        )
        jobs[doc.doc_id] = job_id
        await worker.enqueue(job_id, force_ocr=force_ocr)
    failed = 0
    for doc_id, job_id in jobs.items():
        while True:
            job = store.get_job(job_id)
            if job is not None and job.status in _DONE:
                break
            await asyncio.sleep(1)
        if job.status == "failed":
            failed += 1
        print(
            f"doc_id={doc_id} status={job.status} chunks={job.chunks_count}"
            f" error={job.error_code or '-'}"
        )
    await worker.stop()
    await http.aclose()
    print(f"done failed={failed}")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--group", default="pko")
    parser.add_argument(
        "--doc-id",
        action="append",
        type=UUID,
        dest="doc_ids",
        help="reindex only this document (repeatable); ignores --group",
    )
    parser.add_argument("--apply", action="store_true", help="actually reindex")
    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help="OCR-repair broken pages regardless of the D-144 threshold "
        "(requires --doc-id; the result is kept only if it retains more text)",
    )
    args = parser.parse_args()
    if args.force_ocr and not args.doc_ids:
        parser.error("--force-ocr requires --doc-id")
    return asyncio.run(run(args.group, args.apply, args.doc_ids, args.force_ocr))


if __name__ == "__main__":
    raise SystemExit(main())
