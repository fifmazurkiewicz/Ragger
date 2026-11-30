"""RT-03: router label evaluation (offline)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ragger_bench.cli import main
from ragger_bench.models import QueryClass
from ragger_bench.router_eval import evaluate, load_predictions, load_router_set

BENCH = Path(__file__).resolve().parents[1]
DRAFT = BENCH / "golden" / "router-v1.yaml"

REPO_GOLDEN = Path(__file__).resolve().parents[1] / "golden" / "golden-router-smoke.yaml"


def write_set(path: Path, rows: list[tuple[str, str]]) -> Path:
    body = "\n".join(f'  - {{id: {i}, query: "pytanie {i}", query_class: {c}}}' for i, c in rows)
    path.write_text(f"version: t\ncases:\n{body}\n", encoding="utf-8")
    return path


def test_draft_set_is_valid_balanced_and_unique() -> None:
    router_set = load_router_set(DRAFT)
    classes = [c.query_class for c in router_set.cases]
    assert router_set.status == "draft" and router_set.review_status == "pending"
    assert {c for c in classes} == set(QueryClass)
    assert all(classes.count(c) >= 6 for c in QueryClass)
    assert len({c.query for c in router_set.cases}) == len(router_set.cases)


def test_golden_retrieval_set_cannot_measure_the_router() -> None:
    """Why RT-03 has its own set: golden-v1 labels every case `retrieve`."""
    import yaml

    golden = yaml.safe_load((BENCH / "golden" / "golden-v1.yaml").read_text())
    labels = {c.get("query_class", "retrieve") for c in golden["cases"]}
    assert labels == {"retrieve"}


def test_perfect_predictions(tmp_path: Path) -> None:
    rows = [("a", "retrieve"), ("b", "refuse"), ("c", "clarify"), ("d", "decompose")]
    router_set = load_router_set(write_set(tmp_path / "s.yaml", rows))
    report = evaluate(router_set, {i: c for i, c in rows})
    assert report["accuracy"] == 1.0 and report["errors"] == []
    assert all(m["f1"] == 1.0 for m in report["per_class"].values())


def test_errors_confusion_and_per_class_metrics(tmp_path: Path) -> None:
    rows = [
        ("a", "retrieve"),
        ("b", "retrieve"),
        ("c", "refuse"),
        ("d", "refuse"),
        ("e", "clarify"),
    ]
    router_set = load_router_set(write_set(tmp_path / "s.yaml", rows))
    predictions = {
        "a": "retrieve",
        "b": "refuse",
        "c": "refuse",
        "d": "retrieve",
        "e": "clarify",
    }
    report = evaluate(router_set, predictions)
    assert report["accuracy"] == 0.6
    assert report["confusion"]["retrieve"] == {"retrieve": 1, "refuse": 1}
    assert report["confusion"]["refuse"] == {"refuse": 1, "retrieve": 1}
    refuse = report["per_class"]["refuse"]
    assert (refuse["precision"], refuse["recall"]) == (0.5, 0.5)
    assert report["per_class"]["decompose"]["support"] == 0
    assert report["per_class"]["decompose"]["f1"] == 0.0
    assert {e["id"] for e in report["errors"]} == {"b", "d"}


def test_missing_prediction_counts_as_wrong_not_skipped(tmp_path: Path) -> None:
    router_set = load_router_set(write_set(tmp_path / "s.yaml", [("a", "retrieve")]))
    report = evaluate(router_set, {})
    assert report["accuracy"] == 0.0 and report["unanswered"] == ["a"]


def test_prediction_for_unknown_case_is_rejected(tmp_path: Path) -> None:
    router_set = load_router_set(write_set(tmp_path / "s.yaml", [("a", "retrieve")]))
    with pytest.raises(ValueError, match="nieznanych"):
        evaluate(router_set, {"a": "retrieve", "ghost": "retrieve"})


@pytest.mark.parametrize("payload", ['["retrieve"]', '{"a": 1}', '{"a": "nonsense"}', "not json"])
def test_malformed_predictions_are_rejected(tmp_path: Path, payload: str) -> None:
    path = tmp_path / "p.json"
    path.write_text(payload)
    with pytest.raises(ValueError):
        load_predictions(path)


def test_duplicate_ids_and_unknown_class_in_the_set_are_rejected(tmp_path: Path) -> None:
    dup = tmp_path / "dup.yaml"
    dup.write_text(
        "version: t\ncases:\n"
        '  - {id: a, query: "pytanie jeden", query_class: retrieve}\n'
        '  - {id: a, query: "pytanie dwa", query_class: refuse}\n'
    )
    with pytest.raises(ValueError, match="duplikaty"):
        load_router_set(dup)
    bad = write_set(tmp_path / "bad.yaml", [("a", "chitchat")])
    with pytest.raises(ValueError):
        load_router_set(bad)


def test_cli_exit_code_follows_min_accuracy_and_writes_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cases = write_set(tmp_path / "s.yaml", [("a", "retrieve"), ("b", "refuse")])
    predictions = tmp_path / "p.json"
    predictions.write_text(json.dumps({"a": "retrieve", "b": "retrieve"}))
    out = tmp_path / "report.json"
    base = ["router-eval", str(predictions), "--cases", str(cases), "--json", str(out)]
    assert main(base) == 0
    assert main([*base, "--min-accuracy", "0.9"]) == 1
    assert main([*base, "--min-accuracy", "0.5"]) == 0
    assert json.loads(out.read_text())["accuracy"] == 0.5
    assert "oczekiwano refuse, jest retrieve" in capsys.readouterr().out


def test_cli_rejects_bad_input_with_exit_2(tmp_path: Path) -> None:
    cases = write_set(tmp_path / "s.yaml", [("a", "retrieve")])
    predictions = tmp_path / "p.json"
    predictions.write_text('{"a": "nonsense"}')
    assert main(["router-eval", str(predictions), "--cases", str(cases)]) == 2
