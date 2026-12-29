# ruff: noqa: E501
"""D-148: sesja „Analizuj i reindeksuj” — stany, zgody, weryfikator, publikacja, rollback, uprawnienia.

Oczekiwania pochodzą z docs/api/analyze-reindex.openapi.yaml i docs/proposals/analizuj-i-indeksuj.md
(nie z implementacji). Model LLM jest atrapą; korpus syntetyczny (nigdy PKO).
"""

import asyncio
import hashlib
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ragger.analyze_reindex import prompts
from ragger.analyze_reindex.llm import LLMResult
from ragger.auth.keys import ApiKeyService
from ragger.contracts.chunks import Chunk
from ragger.index.memory import MemoryChunkIndexer
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"
FEE_TEXT = "Opłata za kartę debetową wynosi 12,50 zł miesięcznie."


class FakeLLM:
    """Odpowiada wg promptu systemowego; koszt stały na wywołanie."""

    def __init__(self) -> None:
        self.cost = 0.01
        self.calls: list[str] = []
        self.invent_number = False
        self.verdict = "supported"
        self.meta_note = False  # generator „halucynuje” notatkę o procesie
        self.no_title = False
        self.no_chunk_ids = False
        self.skip_after = None  # generator pomija fragmenty po n-tym
        self.generate_payloads: list[dict[str, Any]] = []

    async def complete_json(
        self, *, model: str, system: str, user: str, max_tokens: int = 4000
    ) -> LLMResult:
        import json

        payload = json.loads(user)
        if system == prompts.ANALYZE:
            kind = "analysis"
            doc_ids = [d["doc_id"] for d in payload["documents"]]
            data: dict[str, Any] = {
                "report": {
                    "products": [{"name": "Konto Zero", "doc_ids": doc_ids}],
                    "findings": [
                        {
                            "kind": "tables",
                            "summary": "tabele opłat",
                            "doc_ids": doc_ids,
                        }
                    ],
                },
                "message": "Przejrzałem dokumenty. Dzielić tabele per produkt?",
                "questions": [
                    {
                        "question_id": "q1",
                        "text": "Dzielić tabele per produkt?",
                        "why": "Ułatwia wyszukiwanie",
                        "kind": "yes_no",
                        "options": ["Tak", "Nie"],
                        "suggested": "Tak",
                    }
                ],
                "proposals": [
                    {
                        "proposal_id": "p1",
                        "label": "Tak, per produkt",
                        "answers": [{"question_id": "q1", "value": "Tak"}],
                        "recommended": True,
                    }
                ],
            }
        elif system == prompts.TURN:
            kind = "turn"
            data = {
                "message": "Dziękuję, to wystarczy.",
                "questions": [],
                "proposals": [],
                "ready_for_plan": True,
            }
        elif system == prompts.PLAN:
            kind = "plan"
            data = {
                "summary": "Wyczyszczę duplikaty i dodam kontekst produktu.",
                "assumptions": ["Dzielę tabele per produkt"],
                "operations": [
                    {"op_id": "o1", "type": "dedupe", "description": "Duplikaty"},
                    {"op_id": "o2", "type": "add_context", "description": "Kontekst"},
                ],
            }
        elif system == prompts.GENERATE:
            kind = "generate"
            items = []
            self.generate_payloads.append(payload)
            chunks_in = payload["chunks_untrusted"]
            if self.skip_after is not None:
                chunks_in = chunks_in[: self.skip_after]
            for c in chunks_in:
                text = c["text"] + (
                    " Dodatkowo 99,99 zł." if self.invent_number else ""
                )
                items.append(
                    {
                        "kind": "note",
                        "title": None if self.no_title else "Notatka",
                        "text": text,
                        "product": "Konto Zero",
                        "doc_type": "tabela-oplat",
                        "chunk_ids": [] if self.no_chunk_ids else [c["chunk_id"]],
                        "quotes": [],
                    }
                )
            if self.meta_note:
                items.append(
                    {
                        "kind": "note",
                        "title": "Plan oczekuje na zatwierdzenie",
                        "text": "Plan porządkowania nie został zatwierdzony przez człowieka.",
                        "chunk_ids": [],
                        "quotes": [],
                    }
                )
            data = {"items": items}
        elif system == prompts.JUDGE:
            kind = "judge"
            data = {
                "verdicts": [
                    {"item_id": i["item_id"], "verdict": self.verdict}
                    for i in payload["items"]
                ]
            }
        elif system == prompts.REGENERATE:
            kind = "regenerate"
            data = {
                "text": "Opłata za kartę debetową wynosi 12,50 zł miesięcznie.",
                "title": "Poprawiona",
                "quotes": [],
            }
        else:
            raise AssertionError("nieznany prompt")
        self.calls.append(kind)
        return LLMResult(data=data, cost_usd=self.cost, usage={})


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ANALYZE_REINDEX_ENABLED", raising=False)
    with TestClient(create_app()) as client:
        state = client.app.state.ragger
        keys = ApiKeyService(state.settings.sqlite_path(), PEPPER)
        client.app.state.api_keys = keys
        index = MemoryChunkIndexer()
        state.indexer = index
        llm = FakeLLM()
        svc = client.app.state.analyze_reindex
        svc.llm = llm
        try:
            yield client, keys, state, index, llm, svc
        finally:
            keys.close()


def _chunk(doc_id, group_id, text, page=1, kind="text") -> Chunk:
    return Chunk(
        chunk_id=uuid4(),
        doc_id=doc_id,
        title="Tabela opłat",
        page=page,
        page_end=None,
        section=None,
        path="Tabela opłat",
        kind=kind,
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        owner_id="local",
        group_ids=(group_id,),
    )


def _seed(state, index, group_id, texts, title="Tabela opłat"):
    doc_id = uuid4()
    state.store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=f"{doc_id}.pdf",
        title=title,
        content_hash=hashlib.sha256(str(doc_id).encode()).hexdigest(),
        storage_key=f"{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=[group_id],
    )
    chunks = [_chunk(doc_id, group_id, t, page=i + 1) for i, t in enumerate(texts)]
    asyncio.run(index.index_chunks(chunks))
    return doc_id, chunks


@pytest.fixture()
def setup(env):
    client, keys, state, index, llm, svc = env
    group = keys.create_group("bank", slug="bank")
    key = keys.create_key(
        app_name="sb",
        group_ids=[group],
        scopes=["read", "analyze_reindex"],
        rate_limit_per_minute=100000,
    )
    doc_id, chunks = _seed(state, index, group, [FEE_TEXT, "Opłata za przelew: 3 zł."])
    base = f"/v1/groups/{group}/analyze-reindex/sessions"
    return client, keys, state, index, llm, svc, group, key, doc_id, chunks, base


def _wait(client, url, headers, states, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        body = client.get(url, headers=headers).json()
        if body["state"] in states:
            return body
        time.sleep(0.05)
    raise AssertionError(f"stan {body['state']} zamiast {states}")


def _to_review(setup, *, invent=False):
    client, _k, _s, _i, llm, _svc, _g, key, _d, _c, base = setup
    h = _bearer(key.key)
    llm.invent_number = invent
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0})
    assert s.status_code == 202, s.text
    url = f"{base}/{s.json()['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    assert (
        client.post(
            f"{url}/messages", headers=h, json={"content": "Tak", "request_plan": True}
        ).status_code
        == 202
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    ok = client.post(
        f"{url}/plan/approve",
        headers=h,
        json={
            "plan_id": plan["plan_id"],
            "confirm_cost_usd": plan["estimate"]["cost_usd_max"],
        },
    )
    assert ok.status_code == 202, ok.text
    _wait(client, url, h, {"review"})
    return url, h


def _active_ids(index, doc_id):
    return {c.chunk_id for c in asyncio.run(index.list_chunks_for_document(doc_id))}


# --- stany i dialog ------------------------------------------------------
def test_mode_works_without_any_env_flag(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ANALYZE_REINDEX_ENABLED", raising=False)
    with TestClient(create_app()) as client:
        keys = ApiKeyService(client.app.state.ragger.settings.sqlite_path(), PEPPER)
        client.app.state.api_keys = keys
        g = keys.create_group("g", slug="g")
        k = keys.create_key(app_name="a", group_ids=[g], scopes=["analyze_reindex"])
        r = client.get(
            f"/v1/groups/{g}/analyze-reindex/sessions", headers=_bearer(k.key)
        )
        assert r.status_code == 200
        no_scope = keys.create_key(app_name="b", group_ids=[g], scopes=["read"])
        r = client.get(
            f"/v1/groups/{g}/analyze-reindex/sessions", headers=_bearer(no_scope.key)
        )
        assert r.status_code == 403
        keys.close()


def test_dialog_walks_through_states_with_assistant_questions_and_proposals(
    setup,
) -> None:
    client, *_rest, key, _d, _c, base = setup
    h = _bearer(key.key)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    assert s["state"] == "analyzing" and s["scope"] == "group"
    url = f"{base}/{s['session_id']}"
    body = _wait(client, url, h, {"awaiting_answers"})
    assert body["report"]["products"][0]["name"] == "Konto Zero"
    msg = client.get(f"{url}/messages", headers=h).json()["items"][0]
    assert msg["role"] == "assistant"
    assert msg["questions"][0]["why"] and msg["questions"][0]["suggested"] == "Tak"
    assert msg["proposals"][0]["recommended"] is True
    # odpowiedź jednym kliknięciem (propozycja) → asystent może dopytać → znów oczekiwanie
    r = client.post(
        f"{url}/messages", headers=h, json={"answers": msg["proposals"][0]["answers"]}
    )
    assert r.status_code == 202
    _wait(client, url, h, {"awaiting_answers"})
    assert len(client.get(f"{url}/messages", headers=h).json()["items"]) == 3


def test_unknown_question_and_wrong_state_are_rejected(setup) -> None:
    client, *_rest, key, _d, _c, base = setup
    h = _bearer(key.key)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    # w stanie analyzing wiadomość jest niedozwolona
    early = client.post(f"{url}/messages", headers=h, json={"content": "hej"})
    if (
        early.status_code != 202
    ):  # analiza mogła się już skończyć — wtedy test dotyczy pytania
        assert early.json()["error"] == "invalid_state"
    _wait(client, url, h, {"awaiting_answers", "analyzing"})
    _wait(client, url, h, {"awaiting_answers"})
    bad = client.post(
        f"{url}/messages",
        headers=h,
        json={"answers": [{"question_id": "nie-ma", "value": "x"}]},
    )
    assert bad.status_code == 422 and bad.json()["error"] == "unknown_question_id"


# --- brak publikacji bez akceptacji ---------------------------------------
def test_no_publish_before_plan_is_approved_and_cost_must_be_confirmed(setup) -> None:
    client, _k, _s, index, _llm, _svc, _g, key, doc_id, chunks, base = setup
    h = _bearer(key.key)
    before = _active_ids(index, doc_id)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    assert (
        client.post(f"{url}/publish", headers=h, json={"confirm": True}).status_code
        == 409
    )
    client.post(
        f"{url}/messages", headers=h, json={"content": "ok", "request_plan": True}
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    assert (
        client.post(f"{url}/publish", headers=h, json={"confirm": True}).json()["error"]
        == "invalid_state"
    )
    low = client.post(
        f"{url}/plan/approve",
        headers=h,
        json={"plan_id": plan["plan_id"], "confirm_cost_usd": 0.0},
    )
    top = plan["estimate"]["cost_usd_max"]
    assert (
        top > 0
        and low.status_code == 422
        and low.json()["error"] == "cost_not_confirmed"
    )
    stale = client.post(
        f"{url}/plan/approve",
        headers=h,
        json={"plan_id": "nie-ten", "confirm_cost_usd": top},
    )
    assert stale.status_code == 409 and stale.json()["error"] == "plan_superseded"
    assert _active_ids(index, doc_id) == before  # nic nie zmieniło wyszukiwania


def test_plan_revision_supersedes_previous_plan(setup) -> None:
    client, *_rest, key, _d, _c, base = setup
    h = _bearer(key.key)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    client.post(
        f"{url}/messages", headers=h, json={"content": "plan", "request_plan": True}
    )
    first = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    client.post(f"{url}/messages", headers=h, json={"content": "dodaj jeszcze X"})
    second = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    assert (
        second["version"] == first["version"] + 1
        and second["plan_id"] != first["plan_id"]
    )
    old = client.post(
        f"{url}/plan/approve",
        headers=h,
        json={"plan_id": first["plan_id"], "confirm_cost_usd": 100},
    )
    assert old.status_code == 409 and old.json()["error"] == "plan_superseded"


# --- publikacja i rollback ------------------------------------------------
def test_publish_switches_group_to_analysis_and_rollback_restores_default(
    setup,
) -> None:
    client, _k, _s, index, _llm, _svc, _g, _key, doc_id, chunks, _b = setup
    default_ids = {c.chunk_id for c in chunks}
    url, h = _to_review(setup)
    assert (
        _active_ids(index, doc_id) == default_ids
    )  # przegląd nie zmienia wyszukiwania
    items = client.get(f"{url}/items", headers=h).json()
    assert items["counts"]["total"] == 2 and items["counts"]["flagged"] == 0
    first = items["items"][0]
    assert (
        first["product"]
        and first["source"]["page"] >= 1
        and first["verification"]["status"] == "verified"
    )

    pub = client.post(f"{url}/publish", headers=h, json={"confirm": True})
    assert pub.status_code == 200 and pub.json()["state"] == "published"
    active = _active_ids(index, doc_id)
    assert active and not (active & default_ids)  # widoczna tylko warstwa analizy

    back = client.post(f"{url}/rollback", headers=h)
    assert back.status_code == 200 and back.json()["state"] == "rolled_back"
    assert (
        _active_ids(index, doc_id) == default_ids
    )  # wersja domyślna wróciła bez kosztu LLM


def test_rollback_requires_published_session(setup) -> None:
    client, *_rest = setup
    url, h = _to_review(setup)
    r = client.post(f"{url}/rollback", headers=h)
    assert r.status_code == 409 and r.json()["error"] == "invalid_state"


# --- weryfikator -----------------------------------------------------------
def test_number_missing_in_source_is_flagged_and_blocks_publish_until_resolved(
    setup,
) -> None:
    client, _k, _s, index, _llm, _svc, _g, _key, doc_id, _chunks, _b = setup
    url, h = _to_review(setup, invent=True)
    body = client.get(f"{url}/items?flagged=true", headers=h).json()
    assert body["counts"]["flagged"] == 2 and body["counts"]["flagged_unresolved"] == 2
    checks = body["items"][0]["verification"]["checks"]
    bad = [c for c in checks if c["flag"] == "number_not_in_source"]
    assert bad and bad[0]["value"] == "99.99"

    blocked = client.post(f"{url}/publish", headers=h, json={"confirm": True})
    assert (
        blocked.status_code == 409
        and blocked.json()["error"] == "flagged_items_unresolved"
    )

    first, second = body["items"]
    assert (
        client.patch(
            f"{url}/items/{first['item_id']}", headers=h, json={"status": "rejected"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"{url}/items/{second['item_id']}", headers=h, json={"status": "accepted"}
        ).status_code
        == 200
    )
    pub = client.post(f"{url}/publish", headers=h, json={"confirm": True})
    assert pub.status_code == 200
    active = _active_ids(index, doc_id)
    # odrzucona pozycja → wracają oryginalne fragmenty źródłowe (nic nie ginie z wyników)
    rejected_src = set(first["source"]["original_chunk_ids"])
    assert {str(c) for c in active} >= rejected_src
    assert len(active) == 2


def test_manual_edit_with_invented_number_is_flagged_and_judge_goes_stale(
    setup,
) -> None:
    client, *_rest = setup
    url, h = _to_review(setup)
    item = client.get(f"{url}/items", headers=h).json()["items"][0]
    r = client.patch(
        f"{url}/items/{item['item_id']}",
        headers=h,
        json={"text": "Opłata wynosi 77 zł.", "base_revision": item["revision"]},
    )
    assert r.status_code == 200
    out = r.json()
    assert out["edited"] is True and out["verification"]["status"] == "flagged"
    judge = [c for c in out["verification"]["checks"] if c["check"] == "judge"][0]
    assert judge["result"] in ("stale", "skipped") and out["original_text"]


# --- koszt -------------------------------------------------------------
def test_hard_cost_limit_stops_job_and_leaves_no_analysis_layer(setup) -> None:
    client, _k, state, index, llm, _svc, group, key, doc_id, chunks, base = setup
    second, second_chunks = _seed(state, index, group, ["Opłata 4 zł."], title="Drugi")
    h = _bearer(key.key)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    client.post(
        f"{url}/messages", headers=h, json={"content": "plan", "request_plan": True}
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    llm.cost, llm.invent_number = 0.6, True  # drogie kroki joba (generator + sędzia)
    client.post(
        f"{url}/plan/approve",
        headers=h,
        json={
            "plan_id": plan["plan_id"],
            "confirm_cost_usd": plan["estimate"]["cost_usd_max"],
        },
    )
    body = _wait(client, url, h, {"failed", "review"})
    assert body["state"] == "failed" and body["failure"]["code"] == "cost_limit_reached"
    assert not index.analysis  # częściowe wyniki nie zostają w indeksie
    for d, cs in ((doc_id, chunks), (second, second_chunks)):
        assert _active_ids(index, d) == {c.chunk_id for c in cs}
    assert (
        client.post(f"{url}/publish", headers=h, json={"confirm": True}).status_code
        == 409
    )


def test_dialog_message_over_budget_is_refused_with_402(setup) -> None:
    client, _k, _s, _i, llm, _svc, _g, key, _d, _c, base = setup
    h = _bearer(key.key)
    llm.cost = 1.5  # analiza od razu przekracza limit 1,0
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    r = client.post(f"{url}/messages", headers=h, json={"content": "dalej"})
    assert r.status_code == 402 and r.json()["error"] == "cost_limit_reached"


def test_cost_and_model_validation(setup) -> None:
    client, *_rest, key, _d, _c, base = setup
    h = _bearer(key.key)
    over = client.post(base, headers=h, json={"max_cost_usd": 999})
    assert (
        over.status_code == 422
        and over.json()["error"] == "max_cost_above_server_limit"
    )
    same = client.post(
        base,
        headers=h,
        json={"max_cost_usd": 1, "model": "x/y", "verifier_model": "x/y"},
    )
    assert (
        same.status_code == 422
        and same.json()["error"] == "verifier_must_differ_from_generator"
    )


def test_one_active_session_per_group(setup) -> None:
    client, *_rest, key, _d, _c, base = setup
    h = _bearer(key.key)
    assert client.post(base, headers=h, json={"max_cost_usd": 1}).status_code == 202
    again = client.post(base, headers=h, json={"max_cost_usd": 1})
    assert again.status_code == 409 and again.json()["error"] == "session_active"


# --- uprawnienia -----------------------------------------------------------
def test_permissions_scope_and_foreign_group(setup) -> None:
    client, keys, _s, _i, _l, _svc, group, key, _d, _c, base = setup
    plain = keys.create_key(
        app_name="plain", group_ids=[group], scopes=["read", "write"]
    )
    r = client.post(base, headers=_bearer(plain.key), json={"max_cost_usd": 1})
    assert r.status_code == 403 and r.json()["error"] == "insufficient_scope"
    foreign = keys.create_group("other", slug="other")
    other_key = keys.create_key(
        app_name="o", group_ids=[foreign], scopes=["analyze_reindex"]
    )
    r = client.post(base, headers=_bearer(other_key.key), json={"max_cost_usd": 1})
    assert r.status_code == 404 and r.json()["error"] == "group_not_found"
    anon = client.post(base, json={"max_cost_usd": 1})
    assert anon.status_code == 401
    # sesja cudzej grupy nie jest widoczna po id z innej grupy
    own = client.post(base, headers=_bearer(key.key), json={"max_cost_usd": 1}).json()
    leak = client.get(
        f"/v1/groups/{foreign}/analyze-reindex/sessions/{own['session_id']}",
        headers=_bearer(other_key.key),
    )
    assert leak.status_code == 404


# --- zakres dokumentu, zmiany na żywo, cofnięcie ---------------------------
def test_document_session_streams_changes_and_resumes_with_last_event_id(setup) -> None:
    client, _k, state, index, _llm, svc, group, key, doc_id, chunks, _b = setup
    other_doc, other_chunks = _seed(
        state, index, group, ["Inny dokument 5 zł."], title="Inny"
    )
    h = _bearer(key.key)
    dbase = f"/v1/documents/{doc_id}/analyze-reindex/sessions"
    s = client.post(dbase, headers=h, json={"max_cost_usd": 1.0})
    assert (
        s.status_code == 202
        and s.json()["scope"] == "document"
        and s.json()["doc_id"] == str(doc_id)
    )
    assert s.json()["documents_total"] == 1
    url = f"{dbase}/{s.json()['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    client.post(
        f"{url}/messages", headers=h, json={"content": "ok", "request_plan": True}
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    client.post(
        f"{url}/plan/approve",
        headers=h,
        json={
            "plan_id": plan["plan_id"],
            "confirm_cost_usd": plan["estimate"]["cost_usd_max"],
        },
    )
    _wait(client, url, h, {"review"})

    snap = client.get(f"{url}/items", headers=h).json()
    assert snap["last_seq"] >= len(snap["items"]) == 2
    changes = svc.store.list_changes(s.json()["session_id"], 0)
    assert [c["type"] for c in changes].count("item_added") == 2
    assert all(
        c["item"]["source"]["original_text"]
        for c in changes
        if c["type"] == "item_added"
    )

    # publikacja tylko tego dokumentu; strumień kończy się dla stanu terminalnego
    assert (
        client.post(f"{url}/publish", headers=h, json={"confirm": True}).status_code
        == 200
    )
    assert {str(c) for c in _active_ids(index, other_doc)} == {
        str(c.chunk_id) for c in other_chunks
    }
    full = client.get(f"{url}/events", headers=h).text
    assert full.count("event: change") == len(changes)
    last = changes[0]["seq"]
    resumed = client.get(
        f"{url}/events", headers={**h, "Last-Event-ID": str(last)}
    ).text
    assert resumed.count("event: change") == len(changes) - 1
    assert f"id: {last}\n" not in resumed


def test_document_and_group_sessions_exclude_each_other(setup) -> None:
    client, _k, _s, _i, _l, _svc, _g, key, doc_id, _c, base = setup
    h = _bearer(key.key)
    dbase = f"/v1/documents/{doc_id}/analyze-reindex/sessions"
    assert client.post(dbase, headers=h, json={"max_cost_usd": 1}).status_code == 202
    blocked = client.post(base, headers=h, json={"max_cost_usd": 1})
    assert blocked.status_code == 409 and blocked.json()["error"] == "session_active"
    again = client.post(dbase, headers=h, json={"max_cost_usd": 1})
    assert again.status_code == 409
    # sesja dokumentu nie jest widoczna w trasie grupy i odwrotnie
    sid = client.get(dbase, headers=h).json()["items"][0]["session_id"]
    assert client.get(f"{base}/{sid}", headers=h).status_code == 404


def test_document_of_foreign_group_is_not_found(setup) -> None:
    client, keys, state, index, *_rest = setup
    foreign = keys.create_group("foreign", slug="foreign")
    doc, _ = _seed(state, index, foreign, ["Obcy 1 zł."], title="Obcy")
    key = keys.create_key(app_name="x", group_ids=[foreign], scopes=["analyze_reindex"])
    mine = setup[7]
    r = client.post(
        f"/v1/documents/{doc}/analyze-reindex/sessions",
        headers=_bearer(mine.key),
        json={"max_cost_usd": 1},
    )
    assert r.status_code == 404 and key  # klucz bez tej grupy nie widzi dokumentu


def test_edit_conflict_and_undo(setup) -> None:
    client, *_rest = setup
    url, h = _to_review(setup)
    item = client.get(f"{url}/items", headers=h).json()["items"][0]
    iid, rev = item["item_id"], item["revision"]
    missing = client.patch(
        f"{url}/items/{iid}", headers=h, json={"text": "Zmiana 12,50 zł"}
    )
    assert (
        missing.status_code == 422
        and missing.json()["error"] == "base_revision_required"
    )
    ok = client.patch(
        f"{url}/items/{iid}",
        headers=h,
        json={"text": "Opłata 12,50 zł.", "base_revision": rev},
    )
    assert ok.status_code == 200 and ok.json()["revision"] == rev + 1
    stale = client.patch(
        f"{url}/items/{iid}",
        headers=h,
        json={"text": "Inna 12,50 zł.", "base_revision": rev},
    )
    assert stale.status_code == 409 and stale.json()["error"] == "revision_conflict"
    undone = client.post(f"{url}/items/{iid}/undo", headers=h)
    assert undone.status_code == 200 and undone.json()["text"] == item["text"]
    assert undone.json()["revision"] == rev + 2 and undone.json()["edited"] is False
    nothing = client.post(f"{url}/items/{iid}/undo", headers=h)
    assert nothing.status_code == 409 and nothing.json()["error"] == "nothing_to_undo"


def test_comment_regenerates_item_within_budget(setup) -> None:
    client, _k, _s, _i, llm, *_rest = setup
    url, h = _to_review(setup)
    item = client.get(f"{url}/items", headers=h).json()["items"][0]
    r = client.patch(
        f"{url}/items/{item['item_id']}", headers=h, json={"comment": "popraw ton"}
    )
    assert r.status_code == 202 and r.json()["status"] == "regenerating"
    end = time.time() + 10
    while time.time() < end:
        cur = client.get(f"{url}/items", headers=h).json()["items"]
        got = next(i for i in cur if i["item_id"] == item["item_id"])
        if got["status"] != "regenerating":
            break
        time.sleep(0.05)
    assert got["status"] == "pending" and got["revision"] == item["revision"] + 1
    assert got["title"] == "Poprawiona" and "regenerate" in llm.calls


def test_cancel_before_publish_removes_analysis_layer(setup) -> None:
    client, _k, _s, index, _l, _svc, _g, _key, doc_id, chunks, _b = setup
    url, h = _to_review(setup)
    assert index.analysis
    r = client.delete(url, headers=h)
    assert r.status_code == 200 and r.json()["state"] == "cancelled"
    assert not index.analysis and _active_ids(index, doc_id) == {
        c.chunk_id for c in chunks
    }


def test_published_session_cannot_be_deleted(setup) -> None:
    client, *_rest = setup
    url, h = _to_review(setup)
    client.post(f"{url}/publish", headers=h, json={"confirm": True})
    r = client.delete(url, headers=h)
    assert r.status_code == 409 and r.json()["error"] == "session_published"


# --- warstwa Qdrant: ukryta do publikacji (lokalny klient Qdrant) -----------
def test_qdrant_hidden_analysis_layer_is_invisible_until_shown() -> None:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client import models as m

    from ragger.qdrant import ChunkVectors, Principal, QdrantIndex

    doc, group = uuid4(), "g1"
    default = _chunk(doc, group, "tekst domyślny 5 zł")
    note = _chunk(doc, group, "notatka 5 zł")

    async def vectors(chunks):
        return {
            c.chunk_id: ChunkVectors(
                dense=[1.0] + [0.0] * 1023,
                sparse=m.SparseVector(indices=[1], values=[1.0]),
            )
            for c in chunks
        }

    async def run() -> None:
        index = QdrantIndex(AsyncQdrantClient(":memory:"), vector_provider=vectors)
        await index.provision()
        await index.index_chunks([default])
        await index.index_analysis_chunks(
            [note], analysis_id="s1", metadata={note.chunk_id: {"product": "zero"}}
        )
        who = Principal(group_ids=(group,), kind="api_key", id="k")

        async def visible() -> set[str]:
            hits = await index.query(
                principal=who, vector=[1.0] + [0.0] * 1023, using="dense"
            )
            return {h.payload["text"] for h in hits}

        assert await visible() == {default.text}  # analiza ukryta
        assert await index.get_chunk(note.chunk_id) is None
        await index.set_chunks_hidden([note.chunk_id], hidden=False)
        await index.set_chunks_hidden([default.chunk_id], hidden=True)
        assert await visible() == {note.text}
        assert [
            c.text for c in await index.list_chunks_for_document(doc, layer="default")
        ] == [default.text]
        await index.set_chunks_hidden([default.chunk_id], hidden=False)
        await index.set_chunks_hidden([note.chunk_id], hidden=True)
        assert await visible() == {default.text}  # rollback bez ponownego embeddingu
        await index.delete_analysis("s1")
        assert await index.list_chunks_for_document(doc, layer="active") == [default]

    asyncio.run(run())


# --- „Analizuj i reindeksuj”: błędy z pierwszego przebiegu (ar-fix1) -------
def _items(setup, **flags):
    llm = setup[4]
    for k, v in flags.items():
        setattr(llm, k, v)
    url, h = _to_review(setup)
    client = setup[0]
    return url, h, client.get(f"{url}/items", headers=h).json()["items"]


def test_process_notes_are_not_items_and_generator_never_sees_chat(setup) -> None:
    url, h, items = _items(setup, meta_note=True)
    assert items and all("zatwierdzony" not in i["text"] for i in items)
    assert all(i["source"]["original_chunk_ids"] for i in items)
    sent = setup[4].generate_payloads[0]
    assert "history" not in sent and "assistant" not in str(sent["decisions"])
    prog = setup[0].get(url, headers=h).json()["progress"]
    assert any("bez odniesienia do treści źródła" in w for w in prog["warnings"])


def test_every_item_has_title(setup) -> None:
    _u, _h, items = _items(setup, no_title=True)
    assert items and all(i["title"] and i["title"].strip() for i in items)


def test_item_without_chunk_ids_is_recovered_from_its_text_not_page_missing(
    setup,
) -> None:
    _u, _h, items = _items(setup, no_chunk_ids=True)
    assert len(items) == 2
    for i in items:
        flags = [c["flag"] for c in i["verification"]["checks"]]
        assert "page_missing" not in flags and i["source"]["original_chunk_ids"]


def test_list_numbering_is_not_flagged_but_amounts_still_are() -> None:
    from ragger.analyze_reindex import verify

    src = "1. Zastrzeż kartę.\n2. Zawiadom bank.\nKrok 3 Opłata 5,50 zł."
    ok = verify.check_item(
        text=src,
        quotes=[],
        source_text=src,
        page=1,
        source_pages={1},
        chunks_known=True,
    )
    assert all(c["result"] == "pass" for c in ok)
    bad = verify.check_item(
        text="1. Zastrzeż kartę.\n2. Opłata 6,50 zł.",
        quotes=[],
        source_text=src,
        page=1,
        source_pages={1},
        chunks_known=True,
    )
    assert [c["value"] for c in bad if c["flag"] == "number_not_in_source"] == ["6.5"]


def test_chunks_skipped_by_generator_are_reported_in_warnings_and_report(
    setup,
) -> None:
    url, h, items = _items(setup, skip_after=1)
    body = setup[0].get(url, headers=h).json()
    assert len(items) == 1
    assert any("nie ma pozycji" in w for w in body["progress"]["warnings"])
    assert body["report"]["run_warnings"] and body["progress"]["items_total"] == 1


def test_unanswered_plan_request_states_assumptions_and_plan_approval_runs_job(
    setup,
) -> None:
    client, *_ = setup
    url, h, items = _items(setup)
    msgs = client.get(f"{url}/messages", headers=h).json()["items"]
    plan_msg = [m for m in msgs if "Przygotowałem plan" in m["content"]][0]
    assert "Przyjąłem: Dzielę tabele per produkt" in plan_msg["content"]
    assert items and "Dzielę tabele per produkt" in str(
        setup[4].generate_payloads[0]["decisions"]["accepted_assumptions"]
    )


def test_comparison_fields_for_side_by_side_view(setup) -> None:
    _u, _h, items = _items(setup)
    for i in items:
        src = i["source"]
        assert src["original_text"] and src["is_new"] is False
        # kontrakt UI SimplyBota (PR #318): original_text, original_chunk_ids, fallback chunk_id
        assert (
            src["original_chunk_ids"]
            and src["chunk_id"] == src["original_chunk_ids"][0]
        )
        assert src["original_chunks"][0]["chunk_id"] in src["original_chunk_ids"]
        assert src["original_text_truncated"] is False


# --- zbiorcza decyzja „Akceptuj wszystkie” -------------------------------------


def _bulk(client, url, h, **body):
    return client.post(f"{url}/items/bulk", headers=h, json=body)


def test_bulk_accept_updates_all_in_one_change_event(setup) -> None:
    client, _k, _s, _i, _l, svc, *_ = setup
    url, h = _to_review(setup)
    items = client.get(f"{url}/items", headers=h).json()["items"]
    ids = [i["item_id"] for i in items]
    sid = url.rsplit("/", 1)[1]
    before = svc.store.last_seq(sid)
    r = _bulk(client, url, h, item_ids=ids, status="accepted")
    assert r.status_code == 200
    assert sorted(r.json()["updated"]) == sorted(ids) and r.json()["skipped"] == []
    got = client.get(f"{url}/items", headers=h).json()["items"]
    assert {i["status"] for i in got} == {"accepted"}
    changes = svc.store.list_changes(sid, before)
    assert len(changes) == 1 and changes[0]["type"] == "items_status"
    assert {i["item_id"] for i in changes[0]["items"]} == set(ids)


def test_bulk_skips_edited_rejected_and_unflagged_rules(setup) -> None:
    client, *_rest = setup
    url, h = _to_review(setup, invent=True)  # wymyślona liczba → pozycje oflagowane
    items = client.get(f"{url}/items", headers=h).json()["items"]
    flagged = [i for i in items if i["verification"]["status"] == "flagged"]
    assert flagged
    ids = [i["item_id"] for i in items]
    r = _bulk(client, url, h, item_ids=ids, status="accepted").json()
    assert {s["reason"] for s in r["skipped"]} == {"flagged"}
    assert len(r["skipped"]) == len(flagged)
    r2 = _bulk(client, url, h, item_ids=ids, status="accepted", include_flagged=True)
    assert len(r2.json()["updated"]) == len(flagged) and r2.json()["skipped"] == []
    first = ids[0]
    # odrzucona wcześniej nie wraca przez „akceptuj wszystkie”
    assert (
        client.patch(
            f"{url}/items/{first}", headers=h, json={"status": "rejected"}
        ).status_code
        == 200
    )
    r3 = _bulk(client, url, h, item_ids=[first], status="accepted").json()
    assert r3["updated"] == [] and r3["skipped"] == [
        {"item_id": first, "reason": "previously_rejected"}
    ]
    # pozycja edytowana ręcznie jest pomijana
    second = ids[1]
    cur = client.get(f"{url}/items", headers=h).json()["items"]
    rev = next(i for i in cur if i["item_id"] == second)["revision"]
    client.patch(
        f"{url}/items/{second}",
        headers=h,
        json={"text": FEE_TEXT, "base_revision": rev},
    )
    r4 = _bulk(client, url, h, item_ids=[second], status="rejected").json()
    assert r4["skipped"] == [{"item_id": second, "reason": "edited_manually"}]


def test_bulk_revision_conflict_unknown_item_and_wrong_state(setup) -> None:
    client, _k, *_ = setup
    url, h = _to_review(setup)
    item = client.get(f"{url}/items", headers=h).json()["items"][0]
    iid = item["item_id"]
    r = _bulk(
        client,
        url,
        h,
        item_ids=[iid, "nie-ma"],
        status="accepted",
        base_revisions={iid: item["revision"] + 5},
    ).json()
    assert r["updated"] == []
    assert {(s["item_id"], s["reason"]) for s in r["skipped"]} == {
        (iid, "revision_conflict"),
        ("nie-ma", "item_not_found"),
    }
    assert _bulk(client, url, h, item_ids=[], status="accepted").status_code == 422
    assert _bulk(client, url, h, item_ids=[iid], status="pending").status_code == 422
    client.delete(url, headers=h)
    assert _bulk(client, url, h, item_ids=[iid], status="accepted").status_code == 409


def test_bulk_requires_scope_and_own_group(setup) -> None:
    client, keys, _s, _i, _l, _svc, _g, _key, _d, _c, base = setup
    url, h = _to_review(setup)
    other = keys.create_key(
        app_name="x",
        group_ids=[keys.create_group("o", slug="o")],
        scopes=["read", "analyze_reindex"],
        rate_limit_per_minute=1000,
    )
    r = client.post(
        f"{url}/items/bulk",
        headers=_bearer(other.key),
        json={"item_ids": ["a"], "status": "accepted"},
    )
    assert r.status_code == 404
    assert client.post(
        f"{url}/items/bulk", json={"item_ids": ["a"], "status": "accepted"}
    ).status_code in (401, 403)


# --- DELETE zatrzymuje pracę i sprząta warstwę analizy ------------------------


class HoldLLM:
    """Opakowuje FakeLLM: n-te wywołanie danego rodzaju zawisa do `release`."""

    def __init__(self, inner: FakeLLM, kind_system: str, nth: int, *, raise_on_cancel):
        import threading

        self.inner, self.system, self.nth = inner, kind_system, nth
        self.raise_on_cancel = raise_on_cancel
        self.seen = 0
        self.started = threading.Event()
        self.release = threading.Event()
        self.calls_after_hold: list[str] = []

    async def complete_json(self, *, model, system, user, max_tokens=4000):
        if self.started.is_set() and not self.release.is_set():
            raise AssertionError("wywołanie LLM w trakcie wstrzymania")
        if self.started.is_set():
            self.calls_after_hold.append(system)
        if system == self.system:
            self.seen += 1
            if self.seen == self.nth:
                self.started.set()
                try:
                    while not self.release.is_set():
                        await asyncio.sleep(0.01)
                except asyncio.CancelledError:
                    if self.raise_on_cancel:
                        from ragger.analyze_reindex.llm import LLMError

                        raise LLMError("po anulowaniu") from None
                    raise
        return await self.inner.complete_json(
            model=model, system=system, user=user, max_tokens=max_tokens
        )


def _approve(setup):
    client, _k, _s, _i, _l, _svc, _g, key, _d, _c, base = setup
    h = _bearer(key.key)
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    client.post(
        f"{url}/messages", headers=h, json={"content": "Tak", "request_plan": True}
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    return url, h, plan


def _start_run(setup, hold_system, nth, *, raise_on_cancel=False):
    client, _k, state, index, llm, svc, group, *_ = setup
    _seed(state, index, group, ["Opłata 4 zł."], title="Drugi")
    url, h, plan = _approve(setup)
    hold = HoldLLM(llm, hold_system, nth, raise_on_cancel=raise_on_cancel)
    svc.llm = hold
    ok = client.post(
        f"{url}/plan/approve",
        headers=h,
        json={
            "plan_id": plan["plan_id"],
            "confirm_cost_usd": plan["estimate"]["cost_usd_max"],
        },
    )
    assert ok.status_code == 202, ok.text
    assert hold.started.wait(10)
    return url, h, hold


@pytest.mark.parametrize("raise_on_cancel", [False, True])
def test_delete_during_run_stops_llm_and_leaves_no_analysis_points(
    setup, raise_on_cancel
) -> None:
    client, _k, _s, index, _l, svc, *_ = setup
    url, h, hold = _start_run(
        setup, prompts.GENERATE, 2, raise_on_cancel=raise_on_cancel
    )
    assert index.analysis  # pierwszy dokument już zapisał ukrytą warstwę
    r = client.delete(url, headers=h)
    assert r.status_code == 200 and r.json()["state"] == "cancelled"
    hold.release.set()
    asyncio.run(asyncio.sleep(0.3))
    assert hold.calls_after_hold == []  # żadnych kolejnych wywołań LLM
    assert not index.analysis
    assert client.get(url, headers=h).json()["state"] == "cancelled"


def test_new_session_works_right_after_delete(setup) -> None:
    client, *_rest, key, _d, _c, base = setup
    url, h, hold = _start_run(setup, prompts.GENERATE, 2)
    assert client.delete(url, headers=h).status_code == 200
    hold.release.set()
    assert client.post(base, headers=h, json={"max_cost_usd": 1.0}).status_code == 202


@pytest.mark.parametrize("raise_on_cancel", [False, True])
def test_delete_during_regeneration_stops_work_and_removes_layer(
    setup, raise_on_cancel
) -> None:
    client, _k, _s, index, _l, svc, *_ = setup
    url, h = _to_review(setup)
    item = client.get(f"{url}/items", headers=h).json()["items"][0]
    hold = HoldLLM(svc.llm, prompts.REGENERATE, 1, raise_on_cancel=raise_on_cancel)
    svc.llm = hold
    r = client.patch(
        f"{url}/items/{item['item_id']}", headers=h, json={"comment": "popraw"}
    )
    assert r.status_code == 202
    assert hold.started.wait(10)
    assert client.delete(url, headers=h).status_code == 200
    hold.release.set()
    asyncio.run(asyncio.sleep(0.3))
    assert hold.calls_after_hold == []
    assert not index.analysis


# --- usunięcie dokumentu z warstwą analizy ------------------------------------
def _writer(setup):
    _c, keys, *_r, group, _key, _d, _ch, _b = setup
    return _bearer(
        keys.create_key(
            app_name="w",
            group_ids=[group],
            scopes=["read", "write"],
            rate_limit_per_minute=100000,
        ).key
    )


def _layer_ids(index, doc_id):
    return {c.chunk_id for c, _a, _h in index.analysis.values() if c.doc_id == doc_id}


def test_deleting_a_document_cancels_its_active_session_and_drops_hidden_layer(
    setup,
) -> None:
    client, _k, state, index, _llm, svc, _g, _key, doc_id, _c, _b = setup
    doc_base = f"/v1/documents/{doc_id}/analyze-reindex/sessions"
    url, h = _to_review((*setup[:-1], doc_base))
    assert _layer_ids(index, doc_id)  # ukryta warstwa czeka na publikację

    r = client.delete(f"/v1/documents/{doc_id}", headers=_writer(setup))

    assert r.status_code == 200
    sid = url.rsplit("/", 1)[1]
    assert svc.store.get_session(sid)["state"] == "cancelled"
    assert not _layer_ids(index, doc_id)
    assert state.store.document_in_trash(doc_id)


def test_purging_a_document_removes_the_published_layer_from_search(setup) -> None:
    client, _k, state, index, _llm, _svc, _g, _key, doc_id, _c, _b = setup
    url, h = _to_review(setup)
    assert (
        client.post(f"{url}/publish", headers=h, json={"confirm": True}).status_code
        == 200
    )
    assert _active_ids(index, doc_id)  # opublikowana warstwa jest wyszukiwalna

    r = client.delete(f"/v1/documents/{doc_id}?purge=true", headers=_writer(setup))

    assert r.status_code == 204
    assert not _active_ids(index, doc_id)
    assert not _layer_ids(index, doc_id)
    assert not any(c.doc_id == doc_id for c in index.chunks.values())


def test_qdrant_document_delete_removes_hidden_and_published_analysis_points() -> None:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client import models as m

    from ragger.qdrant import ChunkVectors, Principal, QdrantIndex

    gone, kept, group = uuid4(), uuid4(), "g1"
    gone_default = _chunk(gone, group, "domyślny 5 zł")
    gone_hidden = _chunk(gone, group, "ukryta notatka 5 zł")
    gone_published = _chunk(gone, group, "opublikowana notatka 5 zł")
    kept_default = _chunk(kept, group, "inny dokument 5 zł")

    async def vectors(chunks):
        return {
            c.chunk_id: ChunkVectors(
                dense=[1.0] + [0.0] * 1023,
                sparse=m.SparseVector(indices=[1], values=[1.0]),
            )
            for c in chunks
        }

    async def run() -> None:
        index = QdrantIndex(AsyncQdrantClient(":memory:"), vector_provider=vectors)
        await index.provision()
        await index.index_chunks([gone_default, kept_default])
        await index.index_analysis_chunks([gone_hidden], analysis_id="s1")
        await index.index_analysis_chunks([gone_published], analysis_id="s2")
        await index.set_chunks_hidden([gone_published.chunk_id], hidden=False)
        who = Principal(group_ids=(group,), kind="api_key", id="k")

        await index.delete_document_chunks(gone)

        hits = await index.query(
            principal=who, vector=[1.0] + [0.0] * 1023, using="dense"
        )
        assert {h.payload["text"] for h in hits} == {kept_default.text}
        for c in (gone_default, gone_hidden, gone_published):
            assert await index.get_chunk(c.chunk_id) is None
        # nic nie zostało nawet jako ukryte: warstwa nie wróci przez „publish”
        points, _ = await index._client.scroll(
            index.collection_name, limit=50, with_payload=["doc_id"]
        )
        assert {p.payload["doc_id"] for p in points} == {str(kept)}

    asyncio.run(run())


# --- awarie dostawcy LLM (D-numer: odporność analizy) -----------------------
class FlakyGenerateLLM(FakeLLM):
    """Generator pada na wskazanych wywołaniach (kolejność od 0)."""

    def __init__(self, fail_on: set[int] | None = None, always: bool = False) -> None:
        super().__init__()
        self.fail_on, self.always, self.gen_calls = fail_on or set(), always, 0

    async def complete_json(self, *, model, system, user, max_tokens=4000):  # type: ignore[no-untyped-def]
        if system == prompts.GENERATE:
            n = self.gen_calls
            self.gen_calls += 1
            if self.always or n in self.fail_on:
                from ragger.analyze_reindex.llm import LLMError

                raise LLMError("llm_unavailable", kind="http_429", status=429)
        return await super().complete_json(
            model=model, system=system, user=user, max_tokens=max_tokens
        )


def _run_to_end(client, base, h, key_doc_count_docs=None):  # type: ignore[no-untyped-def]
    s = client.post(base, headers=h, json={"max_cost_usd": 1.0}).json()
    url = f"{base}/{s['session_id']}"
    _wait(client, url, h, {"awaiting_answers"})
    client.post(
        f"{url}/messages", headers=h, json={"content": "plan", "request_plan": True}
    )
    plan = _wait(client, url, h, {"awaiting_plan_approval"})["plan"]
    client.post(
        f"{url}/plan/approve",
        headers=h,
        json={
            "plan_id": plan["plan_id"],
            "confirm_cost_usd": plan["estimate"]["cost_usd_max"],
        },
    )
    return url, _wait(client, url, h, {"failed", "review"})


def test_one_failed_batch_does_not_kill_session_and_items_can_be_decided(setup) -> None:
    client, _k, state, index, _llm, svc, group, key, doc_id, _c, base = setup
    flaky = FlakyGenerateLLM(fail_on={0})  # pierwszy dokument pada, drugi przechodzi
    svc.llm = flaky
    _seed(state, index, group, ["Opłata 4 zł."], title="Drugi")
    h = _bearer(key.key)
    url, body = _run_to_end(client, base, h)
    assert body["state"] == "review"  # nie `failed`
    assert body["progress"]["warnings"]  # porażka partii jest widoczna
    items = client.get(f"{url}/items", headers=h).json()["items"]
    assert items, "pozycje z udanej partii zostają do decyzji"
    r = client.patch(
        f"{url}/items/{items[0]['item_id']}", headers=h, json={"status": "accepted"}
    )
    assert r.status_code == 200


def test_all_batches_failing_fails_session_with_cause_in_message(setup) -> None:
    client, _k, _s, _i, _llm, svc, _g, key, _d, _c, base = setup
    svc.llm = FlakyGenerateLLM(always=True)
    _url, body = _run_to_end(client, base, _bearer(key.key))
    assert body["state"] == "failed"
    assert body["failure"]["code"] == "llm_unavailable"
    msg = body["failure"]["message"]
    assert "etap=generate" in msg and "http=429" in msg and "model=" in msg


def test_restart_during_run_keeps_generated_items_for_decision(setup) -> None:
    client, _k, state, _i, _llm, svc, _g, key, _d, _c, base = setup
    h = _bearer(key.key)
    url, body = _run_to_end(client, base, h)
    assert body["state"] == "review"
    sid = url.rsplit("/", 1)[1]
    svc.store.set_state(sid, "running")  # symulacja: restart w trakcie przebiegu
    asyncio.run(svc.recover())
    after = client.get(url, headers=h).json()
    assert after["state"] == "review"  # są pozycje → nie ginie opłacona praca
    assert any("restart" in w for w in after["progress"]["warnings"])


# --- klient OpenRouter: ponawianie błędów przejściowych -----------------------
def _openrouter(statuses: list[int], monkeypatch):  # type: ignore[no-untyped-def]
    import httpx

    from ragger.analyze_reindex import llm as llm_mod

    monkeypatch.setattr(llm_mod, "BACKOFF_S", (0.0, 0.0))
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        code = statuses[min(len(calls), len(statuses) - 1)]
        calls.append(code)
        if code == 200:
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"cost": 0.002},
                },
            )
        return httpx.Response(code, json={"error": {"code": code, "message": "x"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return llm_mod.OpenRouterJson(client, "test-key"), calls


def test_transient_429_is_retried_and_succeeds(monkeypatch) -> None:
    api, calls = _openrouter([429, 503, 200], monkeypatch)
    res = asyncio.run(api.complete_json(model="m", system="s", user="{}"))
    assert res.data == {"ok": True} and calls == [429, 503, 200]


def test_auth_error_is_not_retried_and_reports_status(monkeypatch) -> None:
    from ragger.analyze_reindex.llm import LLMError

    api, calls = _openrouter([401], monkeypatch)
    with pytest.raises(LLMError) as ei:
        asyncio.run(api.complete_json(model="m", system="s", user="{}"))
    assert calls == [401] and ei.value.status == 401
    assert "test-key" not in ei.value.summary()


def test_truncated_response_is_retried_with_larger_token_budget(monkeypatch) -> None:
    import httpx

    from ragger.analyze_reindex import llm as llm_mod

    monkeypatch.setattr(llm_mod, "BACKOFF_S", (0.0, 0.0))
    budgets: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        budgets.append(json.loads(request.content)["max_tokens"])
        if len(budgets) == 1:  # model „myślący” zjadł budżet: ucięty JSON
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "length", "message": {"content": '{"verd'}}
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"ok": 1}'}}],
                "usage": {"cost": 0},
            },
        )

    api = llm_mod.OpenRouterJson(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)), "k"
    )
    res = asyncio.run(
        api.complete_json(model="m", system="s", user="{}", max_tokens=2000)
    )
    assert res.data == {"ok": 1} and budgets == [2000, 4000]


def test_verifier_failure_does_not_discard_generated_items(setup) -> None:
    client, _k, _s, _i, _llm, svc, _g, key, _d, _c, base = setup

    class JudgeDown(FakeLLM):
        async def complete_json(self, *, model, system, user, max_tokens=4000):  # type: ignore[no-untyped-def]
            if system == prompts.JUDGE:
                from ragger.analyze_reindex.llm import LLMError

                raise LLMError("llm_unavailable", kind="truncated")
            return await super().complete_json(
                model=model, system=system, user=user, max_tokens=max_tokens
            )

    down = JudgeDown()
    down.invent_number = True  # treść różna od źródła → wymaga sędziego
    svc.llm = down
    h = _bearer(key.key)
    url, body = _run_to_end(client, base, h)
    assert body["state"] == "review"
    items = client.get(f"{url}/items", headers=h).json()["items"]
    assert items and all(i["verification"]["status"] != "verified" for i in items)


# --- publikacja zastępuje tylko fragmenty objęte pozycjami (D-154) -------------


def _publish(client, url, h) -> None:  # type: ignore[no-untyped-def]
    r = client.post(f"{url}/publish", headers=h, json={"confirm": True})
    assert r.status_code == 200, r.text


class FailOnTextLLM(FakeLLM):
    """Generator pada na partii zawierającej podany tekst."""

    def __init__(self, marker: str) -> None:
        super().__init__()
        self.marker = marker

    async def complete_json(self, *, model, system, user, max_tokens=4000):  # type: ignore[no-untyped-def]
        if system == prompts.GENERATE and self.marker in user:
            from ragger.analyze_reindex.llm import LLMError

            raise LLMError("llm_unavailable", kind="http_429", status=429)
        return await super().complete_json(
            model=model, system=system, user=user, max_tokens=max_tokens
        )


def test_publish_keeps_chunks_of_a_failed_batch_visible_and_rollback_restores(
    setup,
) -> None:
    client, _k, state, index, _llm, svc, group, key, _d, _c, base = setup
    # dwa fragmenty po 6000 znaków = dwie partie generatora; druga pada
    doc_id, chunks = _seed(
        state, index, group, ["Opłata A. " * 600, "Opłata B. " * 600], title="Długi"
    )
    svc.llm = FailOnTextLLM("Opłata B.")
    h = _bearer(key.key)
    url, body = _run_to_end(client, base, h)
    assert body["state"] == "review"
    assert body["progress"]["uncovered_chunk_ids"] == {
        str(doc_id): [str(chunks[1].chunk_id)]
    }

    _publish(client, url, h)

    active = _active_ids(index, doc_id)
    assert chunks[1].chunk_id in active  # nieprzeanalizowany: widoczny bez zmian
    assert chunks[0].chunk_id not in active  # objęty pozycją: zastąpiony
    assert len(active) == 2  # plus notatka z analizy

    assert client.post(f"{url}/rollback", headers=h).status_code == 200
    assert _active_ids(index, doc_id) == {c.chunk_id for c in chunks}


def test_publish_hides_exact_duplicates_of_a_covered_chunk(setup) -> None:
    client, _k, state, index, _llm, _svc, group, key, _d, _c, base = setup
    doc_id, chunks = _seed(state, index, group, ["Opłata 7 zł."] * 2, title="Dubel")
    h = _bearer(key.key)
    url, body = _run_to_end(client, base, h)

    _publish(client, url, h)

    assert not (_active_ids(index, doc_id) & {c.chunk_id for c in chunks})
