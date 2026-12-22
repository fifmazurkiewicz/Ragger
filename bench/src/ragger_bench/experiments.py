"""QA-10: golden-v1 items and links to the backend's Langfuse traces."""

import json
import os
import time
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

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
    client: httpx.Client,
    name: str,
    dataset_id: str,
    case: GoldenCase,
    trace: str,
    output: dict[str, Any],
    started: int,
) -> None:
    try:
        backend_trace_id = UUID(trace).hex
    except ValueError as exc:
        raise RuntimeError("Niepoprawny trace_id dla eksperymentu") from exc
    span_id = uuid4().hex[:16]
    attributes = {
        "langfuse.experiment.name": name,
        "langfuse.experiment.item.metadata.backend_trace_id": backend_trace_id,
        "langfuse.experiment.id": str(uuid5(NAMESPACE_URL, name)),
        "langfuse.experiment.dataset.id": dataset_id,
        "langfuse.experiment.item.id": item_id(case.id),
        "langfuse.experiment.item.root_observation_id": span_id,
        "langfuse.experiment.item.expected_output": json.dumps(
            item(case)["expectedOutput"], ensure_ascii=False
        ),
        "langfuse.observation.input": json.dumps({"query": case.query}, ensure_ascii=False),
        "langfuse.observation.output": json.dumps(output, ensure_ascii=False),
    }
    span = {
        "name": "ragger-bench/search",
        "traceId": uuid4().hex,
        "spanId": span_id,
        "startTimeUnixNano": str(started),
        "endTimeUnixNano": str(time.time_ns()),
        "attributes": [
            {"key": key, "value": {"stringValue": value}} for key, value in attributes.items()
        ],
    }
    response = client.post(
        "/api/public/otel/v1/traces",
        headers={"x-langfuse-ingestion-version": "4"},
        json={"resourceSpans": [{"scopeSpans": [{"spans": [span]}]}]},
    ).raise_for_status()
    if response.content and int(response.json().get("partialSuccess", {}).get("rejectedSpans", 0)):
        raise RuntimeError("Langfuse odrzucił span eksperymentu")


def parse_pipeline(text: str) -> Any:
    """`--pipeline` JSON; saved pre-D-140 configurations move to Gemini Decisions."""
    raw = json.loads(text)
    if isinstance(raw, dict):
        if raw.get("decider") == "drex_max":
            raw["decider"] = "gemini_decisions"
        if isinstance(raw.get("stages"), dict):
            raw["stages"].pop("drex", None)
    return raw


def pipeline_metadata(raw: dict[str, Any] | None, top_k: int) -> dict[str, Any]:
    if raw is not None and not isinstance(raw, dict):
        raise ValueError("--pipeline wymaga obiektu JSON")
    raw = raw or {}
    defaults = dict.fromkeys(("bm25", "knn", "rerank"), True)
    stages = raw.get("stages", {})
    if (
        not isinstance(stages, dict)
        or stages.keys() - defaults.keys()
        or not all(type(v) is bool for v in stages.values())
    ):
        raise ValueError("nieznane etapy lub niepoprawne przełączniki")
    if raw.keys() - {"stages", "decider", "gemini_model", "ag02", "ag03"}:
        raise ValueError("nieznane ustawienia lejka")
    decider = raw.get("decider", "gemini_decisions")
    if decider not in ("gemini_decisions", "none"):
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
