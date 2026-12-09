"""QA-17: deterministic lexical retrieval on a pinned corpus slice."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from statistics import mean

from .match import match_any_evidence
from .runner import load_golden_cases
from .search import SearchFragment
from .store import Paths, load_manifest


def ranked_pages(query: str, pages: list[tuple[str, int, str]]) -> list[SearchFragment]:
    tokens = re.findall(r"\w+", query)
    if not tokens:
        return []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE corpus USING fts5(doc UNINDEXED, page UNINDEXED, text)")
        db.executemany("INSERT INTO corpus VALUES (?, ?, ?)", pages)
        rows = db.execute(
            "SELECT doc, page, text FROM corpus WHERE corpus MATCH ? ORDER BY rank, doc, page LIMIT 5",
            (" OR ".join(f'"{token}"' for token in tokens),),
        )
        return [SearchFragment(doc_id=d, page=p, text=t) for d, p, t in rows]


def main(argv: list[str] | None = None, paths: Paths | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-hit", type=float, required=True)
    parser.add_argument("--min-recall", type=float, required=True)
    args = parser.parse_args(argv)
    if not all(0 <= v <= 1 for v in (args.min_hit, args.min_recall)):
        parser.error("thresholds must be between zero and one")
    paths = paths or Paths()
    fixture = json.loads((paths.root / "fixtures/gate.json").read_text())
    ids = fixture["ids"]
    if len(ids) != 20 or len(set(ids)) != 20:
        raise ValueError("expected 20 distinct case IDs")
    _, cases = load_golden_cases(paths.golden)
    by_id = {c.id: c for c in cases}
    refs = load_manifest(paths.manifest).by_ref()
    recalls = []
    for case_id in ids:
        case = by_id[case_id]
        rows = ranked_pages(case.query, fixture["pages"])
        recall = mean(match_any_evidence(e, rows, refs).hit for e in case.expected_evidence)
        recalls.append(recall)
        if recall < 1:
            print(f"{case_id} recall@5={recall:.3f}")
    hit, recall = mean(r > 0 for r in recalls), mean(recalls)
    print(f"n={len(ids)} hit@5={hit:.3f} recall@5={recall:.3f}")
    return int(hit < args.min_hit or recall < args.min_recall)


if __name__ == "__main__":
    raise SystemExit(main())
