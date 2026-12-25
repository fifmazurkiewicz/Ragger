"""Uzupełnij w golden secie numery stron i chunki (chunk_id + content_hash) zaindeksowanego dokumentu.

Strona pochodzi z cache Doclinga (corpus/pages), chunki z GET /v1/documents/{id}/chunks.
Dopasowanie po dosłownym cytacie, więc działa także po zmianie chunkera. Z katalogu repo:

    uv run --project bench python benchmarks/wzorcowy-bank/map_chunks.py \
        --backend http://127.0.0.1:8031 --doc-id <uuid>

Klucz API (jeśli backend go wymaga) czytany jest ze zmiennej RAGGER_API_KEY.
"""

import argparse
import os
import sys
from pathlib import Path

import httpx

from ragger_bench.ingest import doc_id_map_path, save_doc_id_map
from ragger_bench.normalize import contains_quote
from ragger_bench.store import Paths, atomic_write, dump_yaml, load_pages, load_yaml

ROOT = Path(__file__).resolve().parent
DOC = "wzorcowy-bank-kwarcowa-przystan"
GOLDEN = ROOT / "golden" / "golden-wzorcowy-v1.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--doc-id", required=True)
    args = parser.parse_args()

    key = os.environ.get("RAGGER_API_KEY", "")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    chunks: list[dict] = []
    offset: int | None = 0
    with httpx.Client(base_url=args.backend, headers=headers, timeout=60) as client:
        while offset is not None:
            resp = client.get(
                f"/v1/documents/{args.doc_id}/chunks",
                params={"offset": offset, "limit": 200},
            )
            resp.raise_for_status()
            chunks += resp.json()["items"]
            offset = resp.json()["next_offset"]

    pages = load_pages(Paths(ROOT).pages_dir, DOC)
    golden = load_yaml(GOLDEN)
    problems = []
    for case in golden["cases"]:
        for evidence in case["expected_evidence"]:
            quote = evidence["quote"]
            found = [n for n, text in sorted(pages.items()) if contains_quote(text, quote)]
            if len(found) != 1:
                problems.append(f"{case['id']}: cytat na stronach {found}: {quote}")
                continue
            evidence["page"] = found[0]
            evidence["chunks"] = [
                {"chunk_id": c["chunk_id"], "content_hash": c["content_hash"]}
                for c in chunks
                if contains_quote(c["text"], quote)
            ]
            if not evidence["chunks"]:
                problems.append(f"{case['id']}: żaden chunk nie zawiera cytatu: {quote}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    atomic_write(GOLDEN, dump_yaml(golden))
    save_doc_id_map(doc_id_map_path(Paths(ROOT).corpus_dir), {args.doc_id: DOC})
    print(f"chunki dokumentu: {len(chunks)}; zapisano {GOLDEN.name} i corpus/doc_id_map.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
