"""Text normalization for verbatim quote matching (D-107: no lemmas)."""

from __future__ import annotations

import re
import unicodedata

_TRANSLATE = str.maketrans(
    {
        "\u00ad": None,  # soft hyphen
        "\u200b": None,  # zero-width space
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u00ab": '"',
        "\u00bb": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "|": " ",  # markdown table cell separator (Docling export)
    }
)
_LINE_BREAK_HYPHEN = re.compile(r"(\w)-[ \t]*\n[ \t]*(\w)")
_TABLE_RULE = re.compile(r"(?<!\w)[-:]{3,}(?!\w)")  # markdown | --- | :---: |
_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Make text comparable: NFKC, casefold, unified punctuation, collapsed whitespace.

    Joins words hyphenated across a line break ("prowi-\\nzja" -> "prowizja") and treats
    markdown table separators as spaces, so a quote spanning table cells still matches.
    """
    text = unicodedata.normalize("NFKC", text)
    text = _LINE_BREAK_HYPHEN.sub(r"\1\2", text)
    text = text.translate(_TRANSLATE)
    text = _TABLE_RULE.sub(" ", text)
    return _SPACE.sub(" ", text).strip().casefold()


def contains_quote(page_text: str, quote: str) -> bool:
    q = normalize(quote)
    if not q:
        return False
    # Granice na znormalizowanym tekście: bez podciągów kwot („10 zł” w „110 zł”, „5%” w „1,5%”).
    pattern = re.compile(rf"(?<![\w,.]){re.escape(q)}(?![\w])")
    return pattern.search(normalize(page_text)) is not None


_WORD = re.compile(r"\w+")


def query_similarity(a: str, b: str) -> float:
    """Jaccard similarity of normalized word sets, for near-duplicate questions."""
    wa, wb = set(_WORD.findall(normalize(a))), set(_WORD.findall(normalize(b)))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)
