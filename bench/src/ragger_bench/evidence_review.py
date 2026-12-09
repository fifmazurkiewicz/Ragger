"""List golden evidence affected by a corpus manifest change."""

import argparse
import json
from pathlib import Path
from typing import TypedDict

from .ingest import doc_id_map_path, load_doc_id_map
from .models import GoldenCase, Manifest
from .normalize import contains_quote
from .runner import load_golden_cases
from .store import Paths, load_manifest
from .validate import PageCache


class Finding(TypedDict):
    case: str
    document: str
    page: int
    reason: str


def review(
    before: Manifest, after: Manifest, cases: list[GoldenCase], pages: PageCache | None
) -> list[Finding]:
    old, new = before.by_ref(), after.by_ref()
    findings: list[Finding] = []
    for case in cases:
        for ev in case.expected_evidence:
            previous = old.get(ev.doc)
            current = new.get(ev.doc)
            if current is None:
                reason = "document_missing"
            elif previous == current:
                continue
            elif ev.page > current.pages:
                reason = "page_removed"
            else:
                text = pages(current.id, ev.page) if pages else None
                if text is None:
                    reason = "verify_new_version"
                elif contains_quote(text, ev.quote):
                    continue
                else:
                    reason = "quote_missing"
            findings.append(Finding(case=case.id, document=ev.doc, page=ev.page, reason=reason))
    return findings


def main() -> None:

    paths = Paths()
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--previous-manifest", type=Path)
    source.add_argument("--deleted", metavar="DOCUMENT")
    source.add_argument("--updated", metavar="DOCUMENT")
    parser.add_argument("--fresh-pages", type=Path, help="Cache extracted from current PDFs")
    args = parser.parse_args()
    _, cases = load_golden_cases(paths.golden)
    current = load_manifest(paths.manifest)
    if args.previous_manifest:
        previous = load_manifest(args.previous_manifest)
    else:
        event_id = args.deleted or args.updated
        mapping = load_doc_id_map(doc_id_map_path(paths.corpus_dir))
        doc = current.by_ref().get(mapping.get(event_id, event_id))
        if doc is None:
            parser.error("unknown document; use a manifest ID or a mapped backend UUID")
        others = Manifest(documents=[entry for entry in current.documents if entry.id != doc.id])
        previous, current = (current, others) if args.deleted else (others, current)
        cases = [
            case.model_copy(
                update={
                    "expected_evidence": [
                        ev for ev in case.expected_evidence if ev.doc in (doc.id, doc.file)
                    ]
                }
            )
            for case in cases
        ]
    findings = review(
        previous,
        current,
        cases,
        PageCache(args.fresh_pages) if args.fresh_pages else None,
    )
    print(json.dumps(findings, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
