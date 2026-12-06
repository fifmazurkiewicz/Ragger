"""Review view and promotion (risks G4, G6, G1)."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import threading
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
import yaml

from ragger_bench.cli import main
from ragger_bench.models import Candidate, GoldenCase
from ragger_bench.promote import promote
from ragger_bench.review import ReviewApp, ReviewError, serve
from ragger_bench.store import dump_yaml, load_candidates_raw, save_candidates

from .conftest import Corpus, abstain_case, lookup_case

NOW = dt.datetime(2026, 11, 29, 12, tzinfo=dt.UTC)


def seed(corpus: Corpus, *cases: dict[str, Any]) -> Path:
    save_candidates(
        corpus.paths.candidates, [Candidate(case=GoldenCase.model_validate(c)) for c in cases]
    )
    return corpus.paths.candidates


def app_for(corpus: Corpus) -> ReviewApp:
    return ReviewApp(corpus.paths.candidates, corpus.refs, corpus.pages, now=lambda: NOW)


def statuses(path: Path) -> dict[str, str]:
    return {c["case"]["id"]: c["review"]["status"] for c in load_candidates_raw(path)}


# --- G4: review state is durable ------------------------------------------------------------


def test_accept_and_reject_survive_restart(corpus: Corpus) -> None:
    path = seed(corpus, lookup_case(), abstain_case())
    app = app_for(corpus)
    app.review("fees-atm-abroad-001", "accept")
    app.review("abstain-001", "reject", note="  pytanie\nniejasne ")
    reopened = app_for(corpus)
    assert statuses(path) == {"fees-atm-abroad-001": "accepted", "abstain-001": "rejected"}
    rejected = next(c for c in reopened.candidates if c.case.id == "abstain-001")
    assert rejected.review.note == "pytanie niejasne"
    assert rejected.review.reviewed_at == NOW


def test_corrected_case_is_saved_and_stays_pending(corpus: Corpus) -> None:
    path = seed(corpus, lookup_case())
    edited = lookup_case(reference_answer="3% wartości, min. 10 zł (Konto Direct).")
    app_for(corpus).review("fees-atm-abroad-001", "save", edited=dump_yaml(edited))
    [raw] = load_candidates_raw(path)
    assert raw["review"]["status"] == "pending"
    assert raw["case"]["reference_answer"] == "3% wartości, min. 10 zł (Konto Direct)."


@pytest.mark.parametrize(
    ("edited", "expected"),
    [
        (
            lookup_case(
                expected_evidence=[{"doc": "ing-toip", "page": 1, "quote": "Opłata, której nie ma"}]
            ),
            "cytat nie występuje",
        ),
        ("query: [niezamknięta", "niepoprawny YAML"),
        (lookup_case(must_abstain=True), "must_abstain"),
    ],
)
def test_invalid_correction_cannot_be_accepted_and_file_is_unchanged(
    corpus: Corpus, edited: dict[str, Any] | str, expected: str
) -> None:
    path = seed(corpus, lookup_case())
    before = path.read_text(encoding="utf-8")
    text = edited if isinstance(edited, str) else dump_yaml(edited)
    with pytest.raises(ReviewError) as err:
        app_for(corpus).review("fees-atm-abroad-001", "accept", edited=text)
    assert expected in str(err.value)
    assert path.read_text(encoding="utf-8") == before


def test_renaming_to_an_existing_id_is_refused(corpus: Corpus) -> None:
    seed(corpus, lookup_case(), abstain_case())
    with pytest.raises(ReviewError, match="zajęte"):
        app_for(corpus).review(
            "abstain-001", "save", edited=dump_yaml(abstain_case(id="fees-atm-abroad-001"))
        )


def test_interrupted_write_keeps_previous_file(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = seed(corpus, lookup_case())
    before = path.read_text(encoding="utf-8")
    app = app_for(corpus)

    def crash(src: str, dst: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(OSError):
        app.review("fees-atm-abroad-001", "accept")
    assert path.read_text(encoding="utf-8") == before
    assert app.candidates[0].review.status == "pending"  # memory matches disk
    leftovers = [p.name for p in path.parent.iterdir() if not p.name.endswith(".lock")]
    assert leftovers == [path.name]  # no temp files left behind


# --- G6: local-only, hostile input ------------------------------------------------------------


@pytest.fixture
def server(corpus: Corpus) -> Iterator[tuple[str, int]]:
    seed(corpus, lookup_case())
    srv = serve(app_for(corpus), port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address[0], srv.server_address[1]
    yield str(host), int(port)
    srv.shutdown()
    srv.server_close()


def request(
    addr: tuple[str, int],
    method: str,
    path: str,
    body: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    conn = http.client.HTTPConnection(*addr, timeout=5)
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Content-Type": "application/json"} | (headers or {})
    conn.request(method, path, body=data, headers=hdrs)
    resp = conn.getresponse()
    payload = resp.read()
    conn.close()
    ctype = resp.getheader("Content-Type", "")
    return resp.status, json.loads(payload) if "json" in ctype else payload.decode()


def test_server_listens_on_localhost_only(server: tuple[str, int]) -> None:
    assert server[0] == "127.0.0.1"


def test_accept_over_http_persists(server: tuple[str, int], corpus: Corpus) -> None:
    status, body = request(
        server, "POST", "/api/review", {"id": "fees-atm-abroad-001", "action": "accept"}
    )
    assert status == 200 and body["review"]["status"] == "accepted"
    assert statuses(corpus.paths.candidates) == {"fees-atm-abroad-001": "accepted"}


@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({"Origin": "https://evil.example"}, 403),
        ({"Content-Type": "text/plain"}, 415),
    ],
)
def test_cross_site_writes_are_refused(
    server: tuple[str, int], corpus: Corpus, headers: dict[str, str], code: int
) -> None:
    status, _ = request(
        server, "POST", "/api/review", {"id": "fees-atm-abroad-001", "action": "accept"}, headers
    )
    assert status == code
    assert statuses(corpus.paths.candidates) == {"fees-atm-abroad-001": "pending"}


def test_page_endpoint_serves_only_manifest_documents(server: tuple[str, int]) -> None:
    ok, body = request(server, "GET", "/api/page?doc=ing-toip&page=1")
    assert ok == 200 and "Wydanie karty" in body["text"]
    for doc in ("../../../etc/passwd", "manifest", "ing-toip.json"):
        status, _ = request(server, "GET", f"/api/page?doc={doc}&page=1")
        assert status == 404


def test_state_and_page_are_served(server: tuple[str, int]) -> None:
    status, html = request(server, "GET", "/")
    assert status == 200 and "<title>Przegląd golden setu</title>" in html
    status, state = request(server, "GET", "/api/state")
    assert state["stats"] == {"pending": 1, "accepted": 0, "rejected": 0, "target": [80, 100]}


def test_review_page_never_renders_document_text_as_html() -> None:
    html = files("ragger_bench").joinpath("review.html").read_text(encoding="utf-8")
    assert (
        "innerHTML" not in html
        and "insertAdjacentHTML" not in html
        and "document.write" not in html
    )


# --- promotion --------------------------------------------------------------------------------


def test_promote_writes_only_accepted_cases(corpus: Corpus) -> None:
    seed(corpus, lookup_case(), abstain_case())
    app_for(corpus).review("fees-atm-abroad-001", "accept")
    assert main(["--root", str(corpus.paths.root), "promote"]) == 0
    golden = yaml.safe_load(corpus.paths.golden.read_text(encoding="utf-8"))
    assert golden["version"] == "golden-v1"
    assert [c["id"] for c in golden["cases"]] == ["fees-atm-abroad-001"]


def test_promote_writes_nothing_when_an_accepted_quote_no_longer_matches(corpus: Corpus) -> None:
    seed(corpus, lookup_case())
    app = app_for(corpus)
    app.review("fees-atm-abroad-001", "accept")
    (corpus.paths.pages_dir / "ing-toip.json").write_text(
        json.dumps({"1": "nowa wersja"}), encoding="utf-8"
    )
    n, report = promote(app.candidates, corpus.paths.golden, corpus.refs, corpus.pages)
    assert n == 1 and not report.ok
    assert not corpus.paths.golden.exists()


# --- review findings 3-9 ------------------------------------------------------------------


def test_generate_appends_and_review_decisions_do_not_overwrite_each_other(corpus: Corpus) -> None:
    from ragger_bench.store import update_candidates

    path = seed(corpus, lookup_case())
    app = app_for(corpus)  # review server started before generate appended anything
    extra = Candidate(case=GoldenCase.model_validate(abstain_case()))
    update_candidates(path, lambda cur: [*cur, extra])  # generate persists a batch
    app.review("fees-atm-abroad-001", "accept")  # reviewer acts on the stale view
    assert statuses(path) == {"fees-atm-abroad-001": "accepted", "abstain-001": "pending"}
    app.review("abstain-001", "reject")  # the appended candidate is reviewable too
    assert statuses(path) == {"fees-atm-abroad-001": "accepted", "abstain-001": "rejected"}


def test_editing_an_accepted_case_is_still_validated(corpus: Corpus) -> None:
    path = seed(corpus, lookup_case())
    app = app_for(corpus)
    app.review("fees-atm-abroad-001", "accept")
    broken = lookup_case(
        expected_evidence=[{"doc": "ing-toip", "page": 1, "quote": "tego nie ma w PDF"}]
    )
    before = path.read_text(encoding="utf-8")
    with pytest.raises(ReviewError, match="cytat"):
        app.review("fees-atm-abroad-001", "save", edited=dump_yaml(broken))
    assert path.read_text(encoding="utf-8") == before


def test_malformed_candidates_file_is_refused_not_overwritten(corpus: Corpus) -> None:
    path = corpus.paths.candidates
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("- to nie jest\n- poprawny plik\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    assert main(["--root", str(corpus.paths.root), "generate", "--dry-run"]) == 2
    assert path.read_text(encoding="utf-8") == before


def test_foreign_host_header_is_refused(server: tuple[str, int]) -> None:
    # DNS rebinding: attacker's domain resolves to 127.0.0.1 but keeps its own Host header.
    for method, target in (("GET", "/api/state"), ("GET", "/api/page?doc=ing-toip&page=1")):
        status, _ = request(server, method, target, headers={"Host": "evil.example:8766"})
        assert status == 421


@pytest.mark.parametrize(
    ("body", "headers"),
    [
        ({"id": "fees-atm-abroad-001", "action": "save", "yaml": {"id": "x"}}, {}),
        ({"id": "fees-atm-abroad-001", "action": "drop"}, {}),
        ({"action": "accept"}, {}),
    ],
)
def test_malformed_review_requests_get_400(
    server: tuple[str, int], corpus: Corpus, body: dict[str, Any], headers: dict[str, str]
) -> None:
    status, data = request(server, "POST", "/api/review", body, headers)
    assert status == 400 and data["errors"]
    assert statuses(corpus.paths.candidates) == {"fees-atm-abroad-001": "pending"}


def test_bad_content_length_does_not_crash_server(server: tuple[str, int]) -> None:
    conn = http.client.HTTPConnection(*server, timeout=5)
    conn.putrequest("POST", "/api/review")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Content-Length", "abc")
    conn.endheaders()
    assert conn.getresponse().status == 413
    conn.close()
    assert request(server, "GET", "/api/state")[0] == 200  # still serving


def test_hostile_pdf_text_is_returned_as_json_data(server: tuple[str, int], corpus: Corpus) -> None:
    payload = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    (corpus.paths.pages_dir / "mbank-fid.json").write_text(
        json.dumps({"1": payload}), encoding="utf-8"
    )
    conn = http.client.HTTPConnection(*server, timeout=5)
    conn.request("GET", "/api/page?doc=mbank-fid&page=1")
    resp = conn.getresponse()
    assert resp.getheader("Content-Type") == "application/json"
    assert resp.getheader("X-Content-Type-Options") == "nosniff"
    assert json.loads(resp.read())["text"] == payload
    conn.close()


def test_promote_does_not_overwrite_published_version(corpus: Corpus) -> None:
    seed(corpus, lookup_case())
    app_for(corpus).review("fees-atm-abroad-001", "accept")
    root = str(corpus.paths.root)
    assert main(["--root", root, "promote"]) == 0
    published = corpus.paths.golden.read_text(encoding="utf-8")
    seed(corpus, lookup_case(), abstain_case())  # reviewer state changed meanwhile
    assert main(["--root", root, "promote"]) == 1
    assert corpus.paths.golden.read_text(encoding="utf-8") == published
    assert main(["--root", root, "promote", "--version", "../../evil"]) == 2
    app_for(corpus).review("abstain-001", "accept")
    assert main(["--root", root, "promote", "--version", "golden-v2"]) == 0


# --- draft golden v1 (owner decision: first 100 valid, review_status pending) ---------------


def test_draft_takes_first_valid_non_rejected_and_is_marked_unreviewed(corpus: Corpus) -> None:
    bad_quote = lookup_case(
        id="bad-001",
        query="Pytanie z cytatem spoza strony?",
        expected_evidence=[{"doc": "ing-toip", "page": 1, "quote": "tego nie ma w PDF"}],
    )
    seed(
        corpus,
        bad_quote,
        lookup_case(),
        abstain_case(),
        abstain_case(id="abstain-002", query="Ile kosztuje kredyt w Pekao?"),
    )
    app_for(corpus).review("abstain-001", "reject")
    n, report = promote(
        app_for(corpus).candidates, corpus.paths.golden, corpus.refs, corpus.pages, draft_limit=2
    )
    assert report.ok and n == 2
    golden = yaml.safe_load(corpus.paths.golden.read_text(encoding="utf-8"))
    assert (golden["status"], golden["review_status"]) == ("draft", "pending")
    assert "NIEZWERYFIKOWANI" in golden["note"]
    assert [c["id"] for c in golden["cases"]] == ["fees-atm-abroad-001", "abstain-002"]


def test_draft_can_be_replaced_by_reviewed_set_but_reviewed_set_is_protected(
    corpus: Corpus, capsys: pytest.CaptureFixture[str]
) -> None:
    seed(corpus, lookup_case())
    root = str(corpus.paths.root)
    assert main(["--root", root, "promote", "--draft", "100"]) == 0
    assert main(["--root", root, "validate", str(corpus.paths.golden)]) == 0
    assert "ROBOCZY golden set" in capsys.readouterr().out
    app_for(corpus).review("fees-atm-abroad-001", "accept")
    assert main(["--root", root, "promote"]) == 0  # draft replaced without --force
    golden = yaml.safe_load(corpus.paths.golden.read_text(encoding="utf-8"))
    assert (golden["status"], golden["review_status"]) == ("reviewed", "accepted")
    assert main(["--root", root, "promote", "--draft", "100"]) == 1  # reviewed set protected


def test_promote_with_nothing_accepted_keeps_the_draft(corpus: Corpus) -> None:
    seed(corpus, lookup_case())
    root = str(corpus.paths.root)
    assert main(["--root", root, "promote", "--draft", "100"]) == 0
    draft = corpus.paths.golden.read_text(encoding="utf-8")
    assert main(["--root", root, "promote"]) == 2  # 0 accepted: refused, draft untouched
    assert corpus.paths.golden.read_text(encoding="utf-8") == draft


def test_draft_size_must_be_positive(corpus: Corpus) -> None:
    seed(corpus, lookup_case())
    with pytest.raises(SystemExit):
        main(["--root", str(corpus.paths.root), "promote", "--draft", "0"])
    assert not corpus.paths.golden.exists()


def test_draft_skips_duplicate_questions_instead_of_failing(corpus: Corpus) -> None:
    dup = lookup_case(id="fees-atm-abroad-002")  # same query, different id
    seed(corpus, lookup_case(), dup, abstain_case())
    n, report = promote(
        app_for(corpus).candidates, corpus.paths.golden, corpus.refs, corpus.pages, draft_limit=10
    )
    assert report.ok and n == 2


def test_review_page_handles_new_shortcuts() -> None:
    html = files("ragger_bench").joinpath("review.html").read_text(encoding="utf-8")
    for needle in (
        'k === "a"',
        'k === "c"',
        'k === "p"',
        "ArrowLeft",
        "ArrowRight",
        "e.altKey",
        "Zatwierdź (A)",
        'id="legend"',
    ):
        assert needle in html
    assert 'e.key === "j"' not in html
