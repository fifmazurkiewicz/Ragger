"""dokument.md -> corpus/pdf/*.pdf (A4) przez python-markdown i Chrome headless.

Uruchom z katalogu repo: uv run --project backend python benchmarks/wzorcowy-bank/build_pdf.py
"""

import os
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).parent
OUT = ROOT / "corpus" / "pdf" / "wzorcowy-bank-kwarcowa-przystan.pdf"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CSS = """
@page { size: A4; margin: 18mm 16mm;
  @bottom-center { content: "Strona " counter(page) " z " counter(pages); font-size: 9pt; }
  @top-right { content: "Bank Kwarcowa Przystań S.A. — dokument fikcyjny"; font-size: 8pt; } }
body { font: 9.5pt/1.38 "Helvetica Neue", Arial, sans-serif; }
h1 { font-size: 18pt; } h2 { font-size: 14pt; } h3 { font-size: 12pt; }
h1, h2, h3 { break-after: avoid; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8px 0; }
th, td { border: 1px solid #555; padding: 3px 6px; text-align: left; vertical-align: top; }
tr { break-inside: avoid; }
"""

body = markdown.markdown((ROOT / "dokument.md").read_text(encoding="utf-8"), extensions=["tables"])
html = (
    '<!doctype html><html lang="pl"><head><meta charset="utf-8">'
    f"<title>Przewodnik Banku Kwarcowa Przystań</title><style>{CSS}</style></head>"
    f"<body>{body}</body></html>"
)
OUT.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    page = Path(tmp) / "dokument.html"
    page.write_text(html, encoding="utf-8")
    subprocess.run(
        [
            CHROME,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={OUT}",
            page.as_uri(),
        ],
        check=True,
        timeout=120,
        capture_output=True,
    )
print(OUT)
