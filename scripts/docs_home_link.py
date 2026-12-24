"""Every static docs/**/*.html page needs a "← Dokumentacja" link back to the MkDocs home.

MkDocs copies these files as-is, so they get no site navigation.

Usage:
    python scripts/docs_home_link.py          # add or repair the link (after archify finalize)
    python scripts/docs_home_link.py --check  # CI: fail if any page lacks it
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"

BLOCK_RE = re.compile(r"\n?<!-- docs-home -->.*?<!-- /docs-home -->", re.S)
BODY_RE = re.compile(r"<body[^>]*>", re.I)


def block(page: Path, docs: Path = DOCS) -> str:
    # Explicit index.html: works in mkdocs serve, in the built site/ and over file://.
    href = Path(os.path.relpath(docs / "index.html", page.parent)).as_posix()
    return (
        "\n<!-- docs-home -->"
        "<style>#docs-home{position:sticky;top:8px;z-index:2147483647;display:flex;align-items:center;"
        "align-self:flex-start;box-sizing:border-box;width:max-content;min-height:44px;margin:8px;"
        "padding:0 14px;border:1px solid #bfc0c0;border-radius:4px;background:#2d3142;color:#fff;"
        "font:600 14px/1 system-ui,sans-serif;text-decoration:none}"
        "#docs-home:focus-visible{outline:3px solid #eb6c36;outline-offset:2px}"
        "@media print{#docs-home{display:none}}</style>"
        f'<a id="docs-home" href="{href}">← Dokumentacja</a>'
        "<!-- /docs-home -->"
    )


def add_link(text: str, page: Path, docs: Path = DOCS) -> str:
    """Return `text` with exactly one up-to-date link right after <body>."""
    text = BLOCK_RE.sub("", text)
    match = BODY_RE.search(text)
    if match is None:
        raise ValueError(f"{page}: no <body> tag")
    return text[: match.end()] + block(page, docs) + text[match.end() :]


def main(argv: list[str], docs: Path = DOCS) -> int:
    check = "--check" in argv
    missing = []
    for page in sorted(docs.rglob("*.html")):
        # newline="" keeps the file's own line endings.
        with page.open(encoding="utf-8", newline="") as f:
            old = f.read()
        if check:
            if block(page, docs) not in old:
                missing.append(page)
        elif (new := add_link(old, page, docs)) != old:
            with page.open("w", encoding="utf-8", newline="") as f:
                f.write(new)
            print(f"link added: {page}")
    for page in missing:
        print(f"missing or stale home link: {page}", file=sys.stderr)
    if missing:
        print("fix: python scripts/docs_home_link.py", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
