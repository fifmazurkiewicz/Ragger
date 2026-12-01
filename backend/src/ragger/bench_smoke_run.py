"""Uruchom golden-smoke-1pct przeciw lokalnemu backendowi (ragger-bench run)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from ragger.config import Settings

GOLDEN_REL = Path("golden/golden-smoke-1pct.yaml")
RUN_TIMEOUT_S = 300


class SmokeRunError(RuntimeError):
    pass


def _bench_available(bench_root: Path) -> bool:
    golden = bench_root / GOLDEN_REL
    return (bench_root / "pyproject.toml").is_file() and golden.is_file()


def run_smoke_1pct(settings: Settings) -> dict[str, Any]:
    """Synhroniczny run; zapis raportu w resolved_bench_reports_dir()."""
    bench_root = settings.resolved_bench_root()
    reports_dir = settings.resolved_bench_reports_dir()
    reports_dir.mkdir(parents=True, exist_ok=True)

    if not _bench_available(bench_root):
        raise SmokeRunError(
            "bench niedostępny w obrazie (brak /bench lub golden-smoke-1pct.yaml)"
        )

    api_key = settings.ragger_api_key.get_secret_value().strip()
    if not api_key:
        raise SmokeRunError("brak RAGGER_API_KEY w środowisku backendu")

    skip_ingest = (bench_root / "corpus" / "doc_id_map.yaml").is_file()
    cmd = [
        "uv",
        "run",
        "ragger-bench",
        "run",
        "--golden",
        str(GOLDEN_REL),
        "--backend",
        settings.resolved_smoke_backend_url(),
        "--api-key-env",
        "RAGGER_API_KEY",
    ]
    if skip_ingest:
        cmd.append("--skip-ingest")

    env = os.environ.copy()
    env["RAGGER_API_KEY"] = api_key
    env["RAGGER_BENCH_REPORTS_DIR"] = str(reports_dir)

    try:
        proc = subprocess.run(
            cmd,
            cwd=bench_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SmokeRunError(f"smoke przekroczył limit {RUN_TIMEOUT_S}s") from exc
    except FileNotFoundError as exc:
        raise SmokeRunError("uv lub ragger-bench niedostępne w kontenerze") from exc

    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-500:]
        raise SmokeRunError(tail or f"ragger-bench exit {proc.returncode}")

    def _mtime(path: Path) -> float:
        return path.stat().st_mtime

    candidates = sorted(reports_dir.glob("*.json"), key=_mtime, reverse=True)
    for path in candidates:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (
            isinstance(raw, dict)
            and raw.get("golden_version") == "golden-smoke-1pct"
            and isinstance(raw.get("run_id"), str)
        ):
            return raw

    raise SmokeRunError("brak nowego raportu golden-smoke-1pct po runie")
