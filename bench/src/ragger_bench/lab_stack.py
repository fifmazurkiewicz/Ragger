"""Own backend per chunk size for the lab: own port, own data dir, own Qdrant collection.

Safety: refuses the shared stack's ports (8000 backend, 5175 UI, 6333 Qdrant) and never
writes the shared `corpus/doc_id_map.yaml`. The OpenRouter key is read by the child
process from `--env-file`; this module never opens or logs it.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from .ingest import IngestError, build_doc_id_map, upload_corpus, wait_jobs
from .lab import BackendHandle, percentile
from .models import ManifestEntry

# shared Raggers (8000/5175/6333) and the isolated cursor stack (16333/18000/15173)
SHARED_PORTS = frozenset({8000, 5175, 6333, 6334, 16333, 18000, 15173})


class StackError(RuntimeError):
    pass


def assert_own_ports(*, backend_port: int, qdrant_url: str) -> None:
    qdrant_port = urlparse(qdrant_url).port
    if backend_port in SHARED_PORTS or qdrant_port in SHARED_PORTS:
        raise StackError(
            f"porty {sorted(SHARED_PORTS)} należą do współdzielonego Raggera — "
            "użyj własnego backendu i własnego Qdrant (np. 26333)"
        )


def _chunk_stats(qdrant_url: str, collection: str) -> dict[str, float]:
    lengths: list[int] = []
    offset = None
    with httpx.Client(base_url=qdrant_url.rstrip("/"), timeout=30) as q:
        while True:
            body = {"limit": 256, "with_payload": ["text"], "with_vector": False}
            if offset is not None:
                body["offset"] = offset
            r = q.post(f"/collections/{collection}/points/scroll", json=body)
            r.raise_for_status()
            result = r.json()["result"]
            lengths += [
                len(p["payload"]["text"]) for p in result["points"] if "text" in p["payload"]
            ]
            offset = result.get("next_page_offset")
            if offset is None:
                break
    return {
        "chunks_total": len(lengths),
        "chars_p50": percentile([float(n) for n in lengths], 50),
        "chars_p95": percentile([float(n) for n in lengths], 95),
        "chars_mean": round(statistics.fmean(lengths), 1) if lengths else 0.0,
    }


class LabStack:
    """Starts one backend per chunk size and ingests the needed corpus documents."""

    def __init__(
        self,
        *,
        repo_root: Path,
        corpus_dir: Path,
        manifest: list[ManifestEntry],
        qdrant_url: str,
        run_id: str,
        base_port: int,
        env_file: Path | None,
        keep: bool = False,
        rerank_top_n: int = 5,
    ) -> None:
        self.repo_root, self.corpus_dir, self.manifest = repo_root, corpus_dir, manifest
        self.qdrant_url, self.run_id, self.base_port = qdrant_url, run_id, base_port
        self.env_file, self.keep = env_file, keep
        self.rerank_top_n = rerank_top_n
        self._n = 0
        assert_own_ports(backend_port=base_port, qdrant_url=qdrant_url)

    def __call__(self, chunk_max_chars: int) -> BackendHandle:
        port = self.base_port + self._n
        self._n += 1
        assert_own_ports(backend_port=port, qdrant_url=self.qdrant_url)
        collection = f"ragger_exp_{self.run_id[:15].lower()}_c{chunk_max_chars}"
        data_dir = Path(tempfile.mkdtemp(prefix=f"ragger-lab-{chunk_max_chars}-"))
        env = {
            **os.environ,
            "RAGGER_DATA_DIR": str(data_dir),
            "CHUNK_MAX_TEXT_CHARS": str(chunk_max_chars),
            "QDRANT_COLLECTION": collection,
            "QDRANT_URL": self.qdrant_url,
            # the rerank stage keeps at most this many results (default 5)
            "RERANK_TOP_N": str(self.rerank_top_n),
            # own throwaway stack: local open mode (R0), no keys from the env file
            "RAGGER_API_KEY_PEPPER": "",
            "RAGGER_API_KEY": "",
        }
        cmd = ["uv", "run", "--project", str(self.repo_root / "backend"), "--group", "ingest"]
        if self.env_file is not None:
            cmd += ["--env-file", str(self.env_file)]
        cmd += ["uvicorn", "ragger.main:app", "--host", "127.0.0.1", "--port", str(port)]
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        client = httpx.Client(base_url=base, timeout=httpx.Timeout(180.0))

        def close() -> None:
            client.close()
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
            if not self.keep:
                shutil.rmtree(data_dir, ignore_errors=True)
                with contextlib.suppress(httpx.HTTPError):
                    httpx.delete(
                        f"{self.qdrant_url.rstrip('/')}/collections/{collection}",
                        timeout=30,
                    )

        try:
            deadline = time.monotonic() + 120
            while True:
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise StackError(f"backend na porcie {port} nie wystartował")
                time.sleep(0.5)
            started = time.monotonic()
            batch = upload_corpus(client, self.manifest, self.corpus_dir)
            if batch.rejected:
                raise IngestError(f"odrzucone pliki: {batch.rejected[:3]}")
            wait_jobs(client, batch.items, timeout_s=3600.0)
            seconds = round(time.monotonic() - started, 1)
            stats = {**_chunk_stats(self.qdrant_url, collection), "seconds": seconds}
        except Exception:
            close()
            raise
        mapping = build_doc_id_map(batch.items)
        return BackendHandle(
            client=client,
            collection=collection,
            doc_map=lambda uuid: mapping.get(uuid),
            ingest=stats,
            close=close,
        )
