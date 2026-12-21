import pytest

from ragger_bench.experiments import item_id, pipeline_metadata


def test_repeated_sync_and_run_share_one_item_per_case() -> None:
    assert item_id("a") == item_id("a")
    assert item_id("a") != item_id("b")


def test_sync_and_two_runs_link_trace_to_same_remote_item() -> None:
    import json

    import httpx

    from ragger_bench.experiments import link, sync
    from ragger_bench.runner import load_golden_cases
    from ragger_bench.store import Paths

    _, cases = load_golden_cases(Paths().golden)
    case = cases[0]
    requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(
            (
                request.method,
                request.url.path,
                json.loads(request.content) if request.content else {},
            )
        )
        return httpx.Response(200, json={})

    with httpx.Client(
        base_url="https://test.invalid", transport=httpx.MockTransport(handle)
    ) as client:
        for index in range(2):
            sync(client, [case])
            link(
                client,
                f"run-{index}",
                "dataset-id",
                case,
                f"{index + 1:032x}",
                {"abstain": False},
                1,
            )
    first, second = [entry[2] for entry in requests if entry[1].endswith("/dataset-items")]
    assert first == second
    assert first["datasetName"] == "golden-v1"
    assert first["expectedOutput"]["expected_facts"] == case.expected_facts
    spans = [
        entry[2]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        for entry in requests
        if entry[1].endswith("/otel/v1/traces")
    ]
    assert len({s["traceId"] for s in spans}) == 2
    for index, span in enumerate(spans):
        attrs = {a["key"]: a["value"]["stringValue"] for a in span["attributes"]}
        assert attrs["langfuse.experiment.item.id"] == first["id"]
        assert attrs["langfuse.experiment.dataset.id"] == "dataset-id"
        assert attrs["langfuse.experiment.item.root_observation_id"] == span["spanId"]
        backend_id = f"{index + 1:032x}"
        assert attrs["langfuse.experiment.item.metadata.backend_trace_id"] == backend_id
        assert span["traceId"] != backend_id
        assert attrs["langfuse.experiment.name"] == f"run-{index}"


def test_partial_credentials_fail_before_requests(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from ragger_bench.experiments import connection

    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "synthetic")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="LANGFUSE_SECRET_KEY"):
        connection()


@pytest.mark.parametrize("raw", [None, {"stages": {"rerank": False}}])
def test_experiment_without_decider_is_named_after_backend_default(raw) -> None:  # type: ignore[no-untyped-def]
    assert pipeline_metadata(raw, 30)["decider"] == "gemini_decisions"
