"""R0 ingest client for bench corpus upload (POST /v1/documents, GET /v1/jobs/{id})."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

from .models import ManifestEntry
from .store import atomic_write, load_yaml


class IngestError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class IngestItem:
    filename: str
    manifest_id: str
    doc_id: str
    job_id: str
    status: str


@dataclass(frozen=True, slots=True)
class IngestBatchResult:
    batch_id: str
    items: list[IngestItem]
    rejected: list[dict[str, Any]]


DOC_ID_MAP_NAME = "doc_id_map.yaml"


def doc_id_map_path(corpus_dir: Path) -> Path:
    return corpus_dir / DOC_ID_MAP_NAME


def load_doc_id_map(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    data = load_yaml(path) or {}
    mapping = data.get("map") if isinstance(data, dict) else None
    if not isinstance(mapping, dict):
        raise IngestError(f"{path}: oczekiwano mapy 'map' (UUID → manifest id)")
    return {str(k): str(v) for k, v in mapping.items()}


def save_doc_id_map(path: Path, mapping: dict[str, str], *, git_commit: str = "") -> None:
    payload: dict[str, Any] = {
        "map": dict(sorted(mapping.items())),
    }
    if git_commit:
        payload["built_from_commit"] = git_commit
    atomic_write(path, yaml.safe_dump(payload, allow_unicode=True, sort_keys=False))


def _pdf_path(corpus_dir: Path, entry: ManifestEntry) -> Path:
    return corpus_dir / entry.file


def upload_corpus(
    client: httpx.Client,
    manifest: list[ManifestEntry],
    corpus_dir: Path,
    *,
    batch_size: int = 10,
) -> IngestBatchResult:
    all_items: list[IngestItem] = []
    rejected: list[dict[str, Any]] = []
    last_batch = ""
    for offset in range(0, len(manifest), batch_size):
        chunk = manifest[offset : offset + batch_size]
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        order: list[ManifestEntry] = []
        for entry in chunk:
            pdf = _pdf_path(corpus_dir, entry)
            if not pdf.is_file():
                rejected.append({"manifest_id": entry.id, "error": f"brak pliku {pdf}"})
                continue
            files.append(("files[]", (pdf.name, pdf.read_bytes(), "application/pdf")))
            order.append(entry)
        if not files:
            continue
        resp = client.post("/v1/documents", files=files)
        if resp.status_code not in (200, 202):
            raise IngestError(f"POST /v1/documents → {resp.status_code}: {resp.text[:500]}")
        body = resp.json()
        last_batch = str(body.get("batch_id", ""))
        items = body.get("items") or []
        if len(items) != len(order):
            raise IngestError("liczba items w odpowiedzi ingest nie zgadza się z plikami")
        for entry, item in zip(order, items, strict=True):
            if item.get("status") == "rejected":
                rejected.append({"manifest_id": entry.id, "error": item.get("error")})
                continue
            all_items.append(
                IngestItem(
                    filename=str(item.get("filename", "")),
                    manifest_id=entry.id,
                    doc_id=str(item.get("doc_id", "")),
                    job_id=str(item.get("job_id", "")),
                    status=str(item.get("status", "")),
                )
            )
    return IngestBatchResult(last_batch, all_items, rejected)


def wait_jobs(
    client: httpx.Client,
    items: list[IngestItem],
    *,
    timeout_s: float = 600.0,
    poll_s: float = 0.25,
) -> None:
    deadline = time.monotonic() + timeout_s
    pending = {item.job_id: item for item in items if item.job_id}
    while pending:
        if time.monotonic() > deadline:
            raise IngestError(f"timeout ingestu; pozostało jobów: {len(pending)}")
        done: list[str] = []
        for job_id, item in pending.items():
            resp = client.get(f"/v1/jobs/{job_id}")
            if resp.status_code == 404:
                raise IngestError(f"job {job_id} nie istnieje")
            if resp.status_code != 200:
                raise IngestError(f"GET /v1/jobs/{job_id} → {resp.status_code}")
            status = resp.json().get("status")
            if status == "completed":
                done.append(job_id)
            elif status == "failed":
                raise IngestError(f"ingest failed dla {item.manifest_id} (job {job_id})")
        for job_id in done:
            pending.pop(job_id, None)
        if pending:
            time.sleep(poll_s)


def build_doc_id_map(items: list[IngestItem]) -> dict[str, str]:
    return {item.doc_id: item.manifest_id for item in items if item.doc_id and item.manifest_id}


def ingest_manifest_corpus(
    base_url: str,
    manifest: list[ManifestEntry],
    corpus_dir: Path,
    *,
    timeout: httpx.Timeout | None = None,
    git_commit: str = "",
    headers: dict[str, str] | None = None,
) -> dict[str, str]:
    map_path = doc_id_map_path(corpus_dir)
    with httpx.Client(
        base_url=base_url.rstrip("/"),
        timeout=timeout or httpx.Timeout(120.0),
        headers=headers,
    ) as client:
        batch = upload_corpus(client, manifest, corpus_dir)
        if batch.rejected:
            raise IngestError(f"odrzucone pliki: {batch.rejected[:3]}")
        wait_jobs(client, batch.items, timeout_s=3600.0)
        mapping = build_doc_id_map(batch.items)
    save_doc_id_map(map_path, mapping, git_commit=git_commit)
    return mapping


def validate_map_coverage(mapping: dict[str, str], manifest: list[ManifestEntry]) -> list[str]:
    missing = [e.id for e in manifest if not any(v == e.id for v in mapping.values())]
    return missing
