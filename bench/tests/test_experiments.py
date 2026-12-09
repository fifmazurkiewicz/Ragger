from ragger_bench.experiments import item_id


def test_repeated_sync_and_run_share_one_item_per_case() -> None:
    assert item_id("a") == item_id("a")
    assert item_id("a") != item_id("b")


def test_sync_and_two_runs_link_trace_to_same_remote_item() -> None:
    import json

    import httpx

    from ragger_bench.experiments import link, pipeline_metadata, sync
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
            link(client, f"run-{index}", case, f"trace-{index}", pipeline_metadata(None, 30))
    first, second = [entry[2] for entry in requests if entry[1].endswith("/dataset-items")]
    assert first == second
    assert first["datasetName"] == "golden-v1"
    assert first["expectedOutput"]["expected_facts"] == case.expected_facts
    runs = [entry[2] for entry in requests if entry[1].endswith("/dataset-run-items")]
    assert [r["datasetItemId"] for r in runs] == [first["id"]] * 2
    assert [r["traceId"] for r in runs] == ["trace-0", "trace-1"]
    assert runs[0]["runName"] != runs[1]["runName"]


def test_partial_credentials_fail_before_requests(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import pytest

    from ragger_bench.experiments import connection

    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "synthetic")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="LANGFUSE_SECRET_KEY"):
        connection()
