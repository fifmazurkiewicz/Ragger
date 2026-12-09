"""QA-10: golden-v1 items and links to the backend's Langfuse traces."""

import os
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import httpx

from .models import GoldenCase

DATASET = "golden-v1"


def item_id(case_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"ragger:golden-v1:{case_id}"))


def connection(*, required: bool = False) -> httpx.Client | None:
    public = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret = os.getenv("LANGFUSE_SECRET_KEY")
    if not public and not secret and not required:
        return None
    if not public or not secret:
        raise ValueError("Ustaw LANGFUSE_PUBLIC_KEY i LANGFUSE_SECRET_KEY dla golden-v1")
    return httpx.Client(
        base_url=os.getenv("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com",
        auth=(public, secret),
        timeout=30,
    )


def item(case: GoldenCase) -> dict[str, Any]:
    expected = case.model_dump(mode="json", exclude={"id", "query", "groups", "kind", "tags"})
    return {
        "datasetName": DATASET,
        "id": item_id(case.id),
        "input": {"query": case.query},
        "expectedOutput": expected,
        "metadata": {
            "case_id": case.id,
            "groups": case.groups,
            "kind": case.kind,
            "tags": case.tags,
        },
    }


def sync(client: httpx.Client, cases: list[GoldenCase]) -> None:
    dataset = client.get("/api/public/v2/datasets/golden-v1")
    if dataset.status_code == 404:
        client.post("/api/public/v2/datasets", json={"name": DATASET}).raise_for_status()
    else:
        dataset.raise_for_status()
    for case in cases:
        client.post("/api/public/dataset-items", json=item(case)).raise_for_status()


def link(
    client: httpx.Client, name: str, case: GoldenCase, trace: str, metadata: dict[str, Any]
) -> None:
    if not trace:
        raise RuntimeError("Brak trace_id dla eksperymentu")
    client.post(
        "/api/public/dataset-run-items",
        json={
            "runName": name,
            "datasetItemId": item_id(case.id),
            "traceId": trace,
            "runMetadata": metadata,
        },
    ).raise_for_status()


def pipeline_metadata(raw: dict[str, Any] | None, top_k: int) -> dict[str, Any]:
    if raw is not None and not isinstance(raw, dict):
        raise ValueError("--pipeline wymaga obiektu JSON")
    raw = raw or {}
    defaults = dict.fromkeys(("bm25", "knn", "drex", "rerank"), True)
    stages = raw.get("stages", {})
    if (
        not isinstance(stages, dict)
        or stages.keys() - defaults.keys()
        or not all(type(v) is bool for v in stages.values())
    ):
        raise ValueError("nieznane etapy lub niepoprawne przełączniki")
    if raw.keys() - {"stages", "decider", "gemini_model", "ag02", "ag03"}:
        raise ValueError("nieznane ustawienia lejka")
    decider = raw.get("decider", "drex_max")
    if decider not in ("drex_max", "gemini_decisions", "none"):
        raise ValueError("nieznany decider")
    merged = defaults | stages
    if not (merged["bm25"] or merged["knn"]):
        raise ValueError("wymagany bm25 lub knn")
    model = raw.get("gemini_model")
    if model is not None and (decider != "gemini_decisions" or not isinstance(model, str)):
        raise ValueError("niepoprawny model decyzyjny")
    if any(type(raw.get(flag, False)) is not bool for flag in ("ag02", "ag03")):
        raise ValueError("ag02 i ag03 wymagają wartości logicznej")
    return {
        "decider": decider,
        "stages": merged,
        "gemini_model": model
        or ("google/gemini-decision-1" if decider == "gemini_decisions" else None),
        "ag02": raw.get("ag02", False),
        "ag03": raw.get("ag03", False),
        "top_k": top_k,
    }
