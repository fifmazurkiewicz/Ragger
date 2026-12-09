"""Shared PL lemmas and versioned, durable BM25 TF weights (no IDF)."""

import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import spacy
from qdrant_client.models import SparseVector
from spacy.tokens import Doc

MODEL = "pl_core_news_sm"
MODEL_VERSION = "3.8.0"
K1, B, AVGDL = 1.2, 0.75, 256
METADATA = json.dumps(
    {
        "schema": 1,
        "model": MODEL,
        "version": MODEL_VERSION,
        "spacy": "3.8",
        "tokens": "lower-lemma-alnum-v1",
        "k1": K1,
        "b": B,
        "avgdl": AVGDL,
    },
    sort_keys=True,
)


def load_polish_model() -> Callable[[str], Doc]:
    nlp = spacy.load(MODEL, exclude=["parser", "ner"])
    if nlp.meta["version"] != MODEL_VERSION:
        raise ValueError("BM25 model mismatch; reindex required")
    return nlp


class PolishBM25:
    def __init__(self, path: Path, *, nlp: Callable[[str], Doc] | None = None) -> None:
        self.path = path
        # Eager load at construction so lifespan (not the first search) pays spaCy cost.
        self._nlp = nlp if nlp is not None else load_polish_model()
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS metadata (value TEXT NOT NULL)")
            rows = db.execute("SELECT value FROM metadata").fetchall()
            if rows and rows != [(METADATA,)]:
                raise ValueError("BM25 configuration mismatch; reindex required")
            if not rows:
                db.execute("INSERT INTO metadata VALUES (?)", (METADATA,))
            db.execute(
                "CREATE TABLE IF NOT EXISTS terms "
                "(id INTEGER PRIMARY KEY CHECK(id BETWEEN 0 AND 4294967295), "
                "lemma TEXT NOT NULL UNIQUE)"
            )

            db.execute(
                "CREATE TABLE IF NOT EXISTS dictionary_identity (value TEXT NOT NULL)"
            )
            identity = db.execute("SELECT value FROM dictionary_identity").fetchone()
            if identity is None:
                self.dictionary_id = str(uuid4())
                db.execute(
                    "INSERT INTO dictionary_identity VALUES (?)", (self.dictionary_id,)
                )
            else:
                self.dictionary_id = identity[0]

    def lemmas(self, text: str) -> list[str]:
        if self._nlp is None:
            self._nlp = load_polish_model()
        return [
            token.lemma_.lower()
            for token in self._nlp(text)
            if not token.is_space
            and not token.is_punct
            and token.lemma_
            and any(c.isalnum() for c in token.lemma_)
        ]

    def document(self, text: str) -> SparseVector:
        return self._encode(text, grow=True)

    def query(self, text: str) -> SparseVector:
        return self._encode(text, grow=False)

    def _encode(self, text: str, *, grow: bool) -> SparseVector:
        lemmas = self.lemmas(text)
        counts = Counter(lemmas)
        indices: list[int] = []
        values: list[float] = []
        with closing(sqlite3.connect(self.path)) as db, db:
            if grow:
                db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT value FROM metadata").fetchall() != [(METADATA,)]:
                raise ValueError("BM25 configuration mismatch; reindex required")
            if db.execute("SELECT value FROM dictionary_identity").fetchall() != [
                (self.dictionary_id,)
            ]:
                raise ValueError("BM25 dictionary mismatch; reindex required")
            for lemma, tf in counts.items():
                row = db.execute(
                    "SELECT id FROM terms WHERE lemma=?", (lemma,)
                ).fetchone()
                if row is None and grow:
                    term_id = db.execute(
                        "SELECT COALESCE(MAX(id)+1,0) FROM terms"
                    ).fetchone()[0]
                    db.execute("INSERT INTO terms VALUES (?,?)", (term_id, lemma))
                elif row is None:
                    continue
                else:
                    term_id = row[0]
                indices.append(term_id)
                values.append(
                    tf * (K1 + 1) / (tf + K1 * (1 - B + B * len(lemmas) / AVGDL))
                )
        return SparseVector(indices=indices, values=values)
