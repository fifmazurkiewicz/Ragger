"""File locations and YAML/JSON persistence (atomic writes)."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .models import Candidate, GoldenCase, Manifest

BENCH_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Paths:
    root: Path = BENCH_ROOT

    @property
    def manifest(self) -> Path:
        return self.root / "corpus" / "manifest.yaml"

    @property
    def corpus_dir(self) -> Path:
        return self.root / "corpus"

    @property
    def pages_dir(self) -> Path:
        return self.root / "corpus" / "pages"

    @property
    def candidates(self) -> Path:
        return self.root / "golden" / "candidates.yaml"

    @property
    def spend(self) -> Path:
        return self.root / "golden" / "spend.yaml"

    @property
    def golden(self) -> Path:
        return self.root / "golden" / "golden-v1.yaml"

    @property
    def reports_dir(self) -> Path:
        override = os.environ.get("RAGGER_BENCH_REPORTS_DIR", "").strip()
        if override:
            return Path(override)
        return self.root / "reports"


def atomic_write(path: Path, text: str) -> None:
    """Write via temp file + rename so an interrupted write never truncates the target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def dump_yaml(data: Any) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100)


def load_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_manifest(path: Path) -> Manifest:
    return Manifest.model_validate(load_yaml(path) or {"documents": []})


def load_pages(pages_dir: Path, doc_id: str) -> dict[int, str]:
    """Page texts from the Docling cache: {"1": "...", "2": "..."} -> {1: ..., 2: ...}."""
    raw = json.loads((pages_dir / f"{doc_id}.json").read_text(encoding="utf-8"))
    return {int(k): str(v) for k, v in raw.items()}


def save_pages(pages_dir: Path, doc_id: str, pages: dict[int, str]) -> None:
    atomic_write(
        pages_dir / f"{doc_id}.json",
        json.dumps({str(k): v for k, v in sorted(pages.items())}, ensure_ascii=False, indent=1),
    )


class CandidateFileError(ValueError):
    pass


def load_candidates_raw(path: Path) -> list[dict[str, Any]]:
    """Raw candidate entries; refuses a malformed file instead of treating it as empty."""
    if not path.exists():
        return []
    data = load_yaml(path)
    if data is None:
        return []
    if not isinstance(data, dict) or not isinstance(data.get("candidates", []), list):
        raise CandidateFileError(f"{path}: oczekiwano mapy z listą 'candidates'")
    items = data.get("candidates") or []
    bad = [i for i, item in enumerate(items) if not isinstance(item, dict)]
    if bad:
        raise CandidateFileError(f"{path}: wpisy {bad} nie są mapami")
    return list(items)


def load_candidates(path: Path) -> list[Candidate]:
    return [Candidate.model_validate(c) for c in load_candidates_raw(path)]


@contextmanager
def file_lock(path: Path) -> Iterator[None]:
    """Exclusive advisory lock shared by generate and review (separate processes)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(f".{path.name}.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def update_candidates(
    path: Path, change: Callable[[list[Candidate]], list[Candidate]]
) -> list[Candidate]:
    """Read-modify-write under the lock, so concurrent writers never drop each other's work."""
    with file_lock(path):
        updated = change(load_candidates(path))
        save_candidates(path, updated)
        return updated


def save_candidates(path: Path, candidates: list[Candidate]) -> None:
    payload = {"candidates": [c.model_dump(mode="json", exclude_none=True) for c in candidates]}
    atomic_write(path, dump_yaml(payload))


def save_golden(
    path: Path,
    cases: list[GoldenCase],
    version: str,
    *,
    status: str = "reviewed",
    review_status: str = "accepted",
    note: str = "",
) -> None:
    payload: dict[str, Any] = {"version": version, "status": status, "review_status": review_status}
    if note:
        payload["note"] = note
    payload["cases"] = [c.model_dump(mode="json") for c in cases]
    atomic_write(path, dump_yaml(payload))


# --- spend ledger (owner's budget covers all generate runs, not one) -------------------------


def load_spend(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = load_yaml(path) or {}
    runs = data.get("runs") if isinstance(data, dict) else None
    if not isinstance(runs, list) or not all(isinstance(r, dict) for r in runs):
        raise CandidateFileError(f"{path}: oczekiwano mapy z listą 'runs'")
    return runs


def spent_total(path: Path) -> float:
    return sum(float(r.get("cost_usd", 0.0)) for r in load_spend(path))


def record_spend(path: Path, run: dict[str, Any]) -> None:
    """Insert or update the run with the same ``id`` (called after every paid call)."""
    with file_lock(path):
        runs = [r for r in load_spend(path) if r.get("id") != run["id"]]
        atomic_write(path, dump_yaml({"runs": [*runs, run]}))
