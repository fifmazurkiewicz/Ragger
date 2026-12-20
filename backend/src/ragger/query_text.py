"""AG-01: deterministic query normalisation (no LLM, microseconds).

Spoken Polish numbers become digits and currency words become symbols, so BM25
and kNN see the same tokens the tariff tables use. Pure function of the text.
"""

from __future__ import annotations

import re

_UNITS = {
    "zero": 0, "jeden": 1, "jedna": 1, "jedno": 1, "dwa": 2, "dwie": 2, "trzy": 3,
    "cztery": 4, "pięć": 5, "sześć": 6, "siedem": 7, "osiem": 8, "dziewięć": 9,
}  # fmt: skip
_TEENS = {
    "dziesięć": 10, "jedenaście": 11, "dwanaście": 12, "trzynaście": 13,
    "czternaście": 14, "piętnaście": 15, "szesnaście": 16, "siedemnaście": 17,
    "osiemnaście": 18, "dziewiętnaście": 19,
}  # fmt: skip
_TENS = {
    "dwadzieścia": 20, "trzydzieści": 30, "czterdzieści": 40, "pięćdziesiąt": 50,
    "sześćdziesiąt": 60, "siedemdziesiąt": 70, "osiemdziesiąt": 80,
    "dziewięćdziesiąt": 90,
}  # fmt: skip
_HUNDREDS = {
    "sto": 100, "dwieście": 200, "trzysta": 300, "czterysta": 400, "pięćset": 500,
    "sześćset": 600, "siedemset": 700, "osiemset": 800, "dziewięćset": 900,
}  # fmt: skip
_THOUSANDS = {"tysiąc", "tysiące", "tysięcy"}
# RG-QUERY-CONTEXT: product names that contain a number word must reach retrieval
# unchanged ("Konto za Zero" is not "Konto za 0"). Pairs of (name pattern, the same
# name as a number normalizer would write it); case-insensitive, inflected forms
# ("w Koncie za Zero") included. Add a pair per product whose name holds a number word.
PROTECTED_NAMES: tuple[tuple[str, str], ...] = (
    (r"kon[tc]\w*\s+za\s+zero", r"kon[tc]\w*\s+za\s+0"),
)
_WORD = re.compile(r"[\wąćęłńóśźż]+", re.IGNORECASE)
_CURRENCY = re.compile(r"^(?:złot\w*|zł|pln)$", re.IGNORECASE)
_PERCENT = re.compile(r"^procent\w*$", re.IGNORECASE)


def _kind(word: str) -> tuple[str, int] | None:
    w = word.lower()
    for kind, table in (
        ("unit", _UNITS), ("teen", _TEENS), ("ten", _TENS), ("hundred", _HUNDREDS),
    ):  # fmt: skip
        if w in table:
            return kind, table[w]
    if w in _THOUSANDS:
        return "thousand", 1000
    return None


def _spoken_numbers(text: str) -> list[tuple[int, int, int]]:
    """Return (start, end, value) spans of number-word runs, longest valid runs."""
    spans: list[tuple[int, int, int]] = []
    cur: tuple[int, int, int, int] | None = None  # start, end, value, rank
    rank_of = {"hundred": 3, "ten": 2, "teen": 1, "unit": 1}
    last_end = 0
    for m in _WORD.finditer(text):
        info = _kind(m.group())
        gap_ok = text[last_end : m.start()].strip() == ""
        if info is None:
            if cur:
                spans.append(cur[:3])
                cur = None
        else:
            kind, value = info
            if kind == "thousand":
                if cur and gap_ok:
                    cur = (cur[0], m.end(), (cur[2] or 1) * 1000, 0)
                else:
                    if cur:
                        spans.append(cur[:3])
                    cur = (m.start(), m.end(), 1000, 0)
            else:
                rank = rank_of[kind]
                # Same or higher place cannot continue a number ("4 90 9" -> 4, 99).
                if (
                    cur
                    and gap_ok
                    and cur[3] > rank
                    or (cur and gap_ok and cur[3] == 0 and cur[2] % 1000 == 0)
                ):
                    cur = (
                        cur[0],
                        m.end(),
                        cur[2] + value,
                        0 if kind == "teen" else rank,
                    )
                else:
                    if cur:
                        spans.append(cur[:3])
                    cur = (m.start(), m.end(), value, rank)
        last_end = m.end()
    if cur:
        spans.append(cur[:3])
    return spans


def _name_re(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){pattern}(?!\w)", re.IGNORECASE)


def _restore_one(original: str, rewritten: str, name: str, digits: str) -> str:
    found = _name_re(name).search(original)
    if not found or _name_re(name).search(rewritten):
        return rewritten
    spelling = found.group()
    return _name_re(digits).sub(lambda _m: spelling, rewritten)


def restore_protected(
    original: str,
    rewritten: str,
    names: tuple[tuple[str, str], ...] = PROTECTED_NAMES,
) -> str:
    """Undo a rewrite (LLM or rule) that turned a protected product name into digits.
    Only names present in `original` are restored, in the user's own spelling."""
    for name, digits in names:
        rewritten = _restore_one(original, rewritten, name, digits)
    return rewritten


def normalize_query(
    text: str, names: tuple[tuple[str, str], ...] = PROTECTED_NAMES
) -> str:
    """Spoken numbers/currency to digits; unchanged when nothing applies.
    Protected product names (see PROTECTED_NAMES) are left exactly as spoken."""
    kept: list[str] = []

    def mask(match: re.Match[str]) -> str:
        kept.append(match.group())
        return f"§{len(kept) - 1}§"

    for name, _digits in names:
        text = _name_re(name).sub(mask, text)
    result = _normalize_numbers(text)
    for i, original in enumerate(kept):
        result = result.replace(f"§{i}§", original)
    return result


def _normalize_numbers(text: str) -> str:
    spans = _spoken_numbers(text)
    if not spans:
        return re.sub(r"\bpln\b", "zł", text, flags=re.IGNORECASE)
    out: list[str] = []
    pos = 0
    i = 0
    while i < len(spans):
        s, e, v = spans[i]
        nxt = spans[i + 1] if i + 1 < len(spans) else None
        out.append(text[pos:s])
        # "cztery dziewięćdziesiąt dziewięć złotych" -> "4,99 zł"
        if (
            nxt
            and v < 1000
            and 10 <= nxt[2] < 100
            and text[e : nxt[0]].strip() == ""
            and (m2 := _WORD.match(text, nxt[1] + 1))
            and _CURRENCY.match(m2.group())
        ):
            out.append(f"{v},{nxt[2]:02d}")
            pos, i = nxt[1], i + 2
            continue
        out.append(str(v))
        pos = e
        i += 1
    out.append(text[pos:])
    result = "".join(out)
    result = re.sub(r"\b(?:złot\w*|pln)\b", "zł", result, flags=re.IGNORECASE)
    result = re.sub(r"\bprocent\w*\b", "%", result, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", result).strip()
