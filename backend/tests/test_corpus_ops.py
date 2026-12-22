"""RG-corpus-ops: product prefix in manifest titles, corpus purge, refetch-manifest.

Expected behavior comes from the owner's request: generic link texts get
"<Produkt> — <tekst linku>" (OWU abbreviated), purge removes a document everywhere,
refetch brings a stale manifest entry in as a new version of the existing document.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
import yaml

from ragger import corpus_ops
from ragger.cli import main as cli_main
from ragger.contracts.index import IndexingError
from ragger.db.store import IngestStore
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.manifest import load_manifest

PDF = b"%PDF-1.4\n% bank document\n"
OLD_SHA = "a" * 64
NEW_SHA = hashlib.sha256(PDF).hexdigest()
URL = "https://www.pkobp.pl/api/public/new.pdf"
PAGE = (
    "https://www.pkobp.pl/klient-indywidualny/ubezpieczenia/ubezpieczenie-turystyczne"
)


def _entry(i: int, title: str, **extra) -> dict:
    return {
        "file": f"produkty/ubezpieczenia/ubezpieczenie-turystyczne--doc{i}.pdf",
        "title": title,
        "area": "produkty/ubezpieczenia",
        "url": f"https://www.pkobp.pl/api/public/{i}.pdf",
        "source_page": PAGE,
        "sha256": f"{i:064x}",
        "bytes": 10,
        **extra,
    }


def _manifest(path: Path, docs: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump({"documents": docs}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return path


def _titles(tmp_path: Path, docs: list[dict], **kw) -> list[str]:
    loaded = load_manifest(_manifest(tmp_path / "m.yaml", docs), **kw)
    return [loaded[d["sha256"]].title for d in docs]


# --- product prefix -----------------------------------------------------------------


def test_generic_link_texts_get_the_product_in_front_and_owu_is_abbreviated(tmp_path):
    docs = [
        _entry(1, "Ogólne Warunki Ubezpieczenia"),
        _entry(2, "Informacja o produkcie ubezpieczeniowym"),
        _entry(3, "Karta produktu"),
    ]
    assert _titles(tmp_path, docs) == [
        "Ubezpieczenie turystyczne — OWU",
        "Ubezpieczenie turystyczne — Informacja o produkcie ubezpieczeniowym",
        "Ubezpieczenie turystyczne — Karta produktu",
    ]


def test_specific_titles_are_left_unchanged(tmp_path):
    docs = [
        _entry(
            1,
            "Regulamin zawierania umów ubezpieczenia PKO Dziecko za pośrednictwem PKO",
        ),
        _entry(
            2, "Postanowienia ogólne", area="toip", source_page="https://x.pl/oplaty"
        ),
    ]
    assert _titles(tmp_path, docs) == [d["title"] for d in docs]


def test_title_already_naming_the_product_is_not_prefixed_again(tmp_path):
    docs = [_entry(1, "Regulamin Ubezpieczenie turystyczne")]
    assert _titles(tmp_path, docs) == ["Regulamin Ubezpieczenie turystyczne"]


def test_repeated_titles_are_told_apart_by_product(tmp_path):
    docs = [
        _entry(1, "Zasady", source_page=PAGE.replace("turystyczne", "dziecka")),
        _entry(2, "Zasady"),
    ]
    assert _titles(tmp_path, docs) == [
        "Ubezpieczenie dziecka — Zasady",
        "Ubezpieczenie turystyczne — Zasady",
    ]


def test_polish_product_name_from_manifest_field_or_products_file(tmp_path):
    docs = [_entry(1, "Karta produktu", product="Ubezpieczenie na życie")]
    assert _titles(tmp_path, docs) == ["Ubezpieczenie na życie — Karta produktu"]
    docs = [_entry(1, "Karta produktu")]
    got = _titles(
        tmp_path,
        docs,
        products={"ubezpieczenie-turystyczne": "Ubezpieczenie turystyczne"},
    )
    assert got == ["Ubezpieczenie turystyczne — Karta produktu"]


def test_truncated_file_prefix_is_not_used_as_a_product_name(tmp_path):
    docs = [
        _entry(
            1,
            "Karta produktu",
            area="toip",
            source_page="https://x.pl/oplaty",
            file="toip/ubezpieczenie-na-wypadek-nowot--karta.pdf",
        )
    ]
    assert _titles(tmp_path, docs) == ["Karta produktu"]


# --- helpers ------------------------------------------------------------------------


class Client:
    async def close(self) -> None:
        return None


class Index(MemoryChunkIndexer):
    async def set_document_metadata(self, doc_id: UUID, metadata) -> None:
        self.metadata = {**getattr(self, "metadata", {}), doc_id: dict(metadata)}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", "p" * 40)
    (tmp_path / "data" / "sqlite").mkdir(parents=True)
    index = Index()

    async def close() -> None:
        return None

    monkeypatch.setattr(corpus_ops, "make_qdrant", lambda s: (Client(), index))
    monkeypatch.setattr(corpus_ops, "make_text_indexer", lambda s, c: (index, close))

    async def parse(path: Path) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# T\n\nOpłata 5 zł.", pages={1: "Opłata 5 zł."}, tables=()
        )

    monkeypatch.setattr(corpus_ops, "parse_document", parse)
    store = IngestStore(tmp_path / "data" / "sqlite" / "ragger.db")
    store.init_schema()
    return store, index, tmp_path


def _add(store, data: Path, filename: str, content_hash: str, groups=("pko",)) -> UUID:
    doc_id = uuid4()
    key = f"pdfs/{doc_id}.pdf"
    (data / "data" / "pdfs").mkdir(parents=True, exist_ok=True)
    (data / "data" / key).write_bytes(b"%PDF-1.4 old")
    store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=filename,
        title=filename.removesuffix(".pdf"),
        content_hash=content_hash,
        storage_key=key,
        created_at=datetime.now(UTC),
        group_ids=list(groups),
        metadata={"product": "konto"},
    )
    return doc_id


# --- purge --------------------------------------------------------------------------


def test_purge_dry_run_and_unknown_id_change_nothing(env, capsys):
    store, index, tmp = env
    doc = _add(store, tmp, "a.pdf", OLD_SHA)
    assert cli_main(["corpus", "purge", "--doc", str(doc), "--dry-run"]) == 0
    assert str(doc) in capsys.readouterr().out
    assert doc in store.document_ids()
    assert cli_main(["corpus", "purge", "--doc", str(doc), "--doc", str(uuid4())]) == 2
    assert doc in store.document_ids()  # nothing purged when any id is unknown


def test_purge_removes_row_chunks_and_stored_file(env, capsys):
    import asyncio

    store, index, tmp = env
    doc, other = _add(store, tmp, "a.pdf", OLD_SHA), _add(store, tmp, "b.pdf", "b" * 64)
    chunks = asyncio.run(
        corpus_ops.build_chunks(corpus_ops.Settings(), store, doc, tmp)
    )
    asyncio.run(index.index_chunks(chunks))
    assert cli_main(["corpus", "purge", "--doc", str(doc)]) == 0
    fresh = IngestStore(tmp / "data" / "sqlite" / "ragger.db")
    assert fresh.document_ids() == [other]
    assert not (tmp / "data" / "pdfs" / f"{doc}.pdf").exists()
    assert (tmp / "data" / "pdfs" / f"{other}.pdf").exists()
    assert not index.chunks


def test_purge_keeps_the_document_when_the_index_is_unavailable(env, capsys):
    store, index, tmp = env
    doc = _add(store, tmp, "a.pdf", OLD_SHA)
    index.fail = True
    assert cli_main(["corpus", "purge", "--doc", str(doc)]) == 1
    assert doc in IngestStore(tmp / "data" / "sqlite" / "ragger.db").document_ids()
    assert (tmp / "data" / "pdfs" / f"{doc}.pdf").exists()
    assert IndexingError  # the failure is the index's, reported as exit 1


# --- refetch-manifest ---------------------------------------------------------------


def _stale_manifest(tmp: Path, file: str) -> Path:
    return _manifest(
        tmp / "dane" / "manifest.yaml",
        [
            {
                "file": file,
                "title": "Ogólne Warunki Ubezpieczenia",
                "area": "produkty/ubezpieczenia",
                "url": URL,
                "source_page": PAGE,
                "effective_from": "1 stycznia 2026",
                "sha256": OLD_SHA,
                "bytes": 1,
            }
        ],
    )


def test_refetch_indexes_a_new_version_of_the_existing_document(
    env, monkeypatch, capsys
):
    store, index, tmp = env
    file = "produkty/ubezpieczenia/ubezpieczenie-turystyczne--ow.pdf"
    doc = _add(store, tmp, "ubezpieczenie-turystyczne--ow.pdf", "c" * 64)
    manifest = _stale_manifest(tmp, file)

    async def download(http, url):
        assert url == URL
        return PDF

    monkeypatch.setattr(corpus_ops, "_download", download)
    assert (
        cli_main(
            ["corpus", "refetch-manifest", "--manifest", str(manifest), "--dry-run"]
        )
        == 0
    )
    assert URL in capsys.readouterr().out
    assert store.document_title(doc) != "Ubezpieczenie turystyczne — OWU"

    assert (
        cli_main(
            ["corpus", "refetch-manifest", "--manifest", str(manifest), "--file", file]
        )
        == 0
    )
    fresh = IngestStore(tmp / "data" / "sqlite" / "ragger.db")
    assert fresh.document_ids() == [doc]  # a new version, not a new document
    assert fresh.document_groups(doc) == ("pko",)
    assert fresh.active_document_by_name("ubezpieczenie-turystyczne--ow.pdf") == (
        doc,
        NEW_SHA,
    )
    assert fresh.document_title(doc) == "Ubezpieczenie turystyczne — OWU"
    meta = fresh.document_metadata(doc)
    assert meta["source_url"] == URL and meta["product"] == "konto"
    assert fresh.completed_job_count(doc) == 1  # the new version job finished
    assert {c.doc_id for c in index.chunks.values()} == {doc}
    assert all(c.group_ids == ("pko",) for c in index.chunks.values())
    assert (manifest.parent / file).read_bytes() == PDF
    saved = yaml.safe_load(manifest.read_text(encoding="utf-8"))["documents"][0]
    assert saved["sha256"] == NEW_SHA and saved["bytes"] == len(PDF)
    assert (manifest.parent / "manifest.yaml.bak").exists()

    capsys.readouterr()
    assert cli_main(["corpus", "refetch-manifest", "--manifest", str(manifest)]) == 0
    assert "0 manifest" in capsys.readouterr().err  # idempotent: nothing left to fetch


def test_refetch_rejects_non_pdf_and_leaves_everything_untouched(env, monkeypatch):
    store, index, tmp = env
    file = "produkty/ubezpieczenia/ubezpieczenie-turystyczne--ow.pdf"
    doc = _add(store, tmp, "ubezpieczenie-turystyczne--ow.pdf", "c" * 64)
    manifest = _stale_manifest(tmp, file)

    async def download(http, url):
        return b"<html>login</html>"

    monkeypatch.setattr(corpus_ops, "_download", download)
    assert cli_main(["corpus", "refetch-manifest", "--manifest", str(manifest)]) == 1
    fresh = IngestStore(tmp / "data" / "sqlite" / "ragger.db")
    assert fresh.active_document_by_name("ubezpieczenie-turystyczne--ow.pdf") == (
        doc,
        "c" * 64,
    )
    assert not index.chunks
    assert (
        yaml.safe_load(manifest.read_text(encoding="utf-8"))["documents"][0]["sha256"]
        == OLD_SHA
    )


def test_refetch_without_existing_document_is_reported_not_created(env, monkeypatch):
    store, index, tmp = env
    manifest = _stale_manifest(tmp, "produkty/x/nieznany.pdf")
    assert cli_main(["corpus", "refetch-manifest", "--manifest", str(manifest)]) == 1
    assert store.document_ids() == []


def test_refetch_unknown_file_filter_is_an_error(env):
    _, _, tmp = env
    manifest = _stale_manifest(tmp, "produkty/x/a.pdf")
    assert (
        cli_main(
            [
                "corpus",
                "refetch-manifest",
                "--manifest",
                str(manifest),
                "--file",
                "nope.pdf",
            ]
        )
        == 2
    )


def test_download_limits_size_and_follows_http_errors(monkeypatch):
    import asyncio

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/missing":
            return httpx.Response(404)
        return httpx.Response(200, content=b"%PDF" + b"x" * 100)

    async def run(path: str, limit: int):
        monkeypatch.setattr(corpus_ops, "MAX_DOWNLOAD_BYTES", limit)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await corpus_ops._download(http, f"https://x.pl{path}")

    assert asyncio.run(run("/ok", 1000)).startswith(b"%PDF")
    with pytest.raises(ValueError):
        asyncio.run(run("/ok", 50))
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(run("/missing", 1000))
