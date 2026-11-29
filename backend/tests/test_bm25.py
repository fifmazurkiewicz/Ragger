import sqlite3

import pytest
import spacy
from spacy.tokens import Doc

from ragger.bm25 import PolishBM25


def tokenizer():
    vocab = spacy.blank("pl").vocab

    def nlp(text):
        words = text.split()
        lemmas = {"karty": "karta", "kartą": "karta", "opłaty": "opłata"}
        return Doc(
            vocab, words=words, lemmas=[lemmas.get(w.lower(), w.lower()) for w in words]
        )

    return nlp


def test_flexion_shared_weights_and_persistent_dictionary(tmp_path):
    path = tmp_path / "terms.sqlite"
    bm = PolishBM25(path, nlp=tokenizer())
    doc = bm.document("Karty karty opłaty !")
    # dl=3, tf=2; independent literal oracle, no IDF.
    assert doc.values == pytest.approx([4.4 / 2.310546875, 2.2 / 1.310546875])
    reopened = PolishBM25(path, nlp=tokenizer())
    query = reopened.query("kartą")
    assert query.indices == [doc.indices[0]]
    assert query.values == pytest.approx([2.2 / 1.303515625])
    assert reopened.document("opłata").indices == [doc.indices[1]]


def test_oov_and_punctuation_are_empty_without_growing_dictionary(tmp_path):
    path = tmp_path / "terms.sqlite"
    bm = PolishBM25(path, nlp=tokenizer())
    assert bm.query("nieznane !").indices == []
    assert bm.document("! ...").values == []
    assert bm.document("karty").indices == [0]


def test_two_instances_keep_term_ids_and_reject_metadata_drift(tmp_path):
    path = tmp_path / "terms.sqlite"
    first = PolishBM25(path, nlp=tokenizer())
    second = PolishBM25(path, nlp=tokenizer())
    assert first.document("karty").indices == [0]
    assert second.document("opłaty karty").indices == [1, 0]
    assert first.query("opłaty").indices == [1]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE metadata SET value='incompatible'")
    with pytest.raises(ValueError, match="reindex"):
        PolishBM25(path, nlp=tokenizer())


def test_installed_polish_model_lemmatizes_flexion(tmp_path):
    bm = PolishBM25(tmp_path / "terms.sqlite")
    assert bm.lemmas("Nie mam karty.") == ["nie", "mieć", "karta"]
    doc = bm.document("karty")
    assert bm.query("kartą").indices == doc.indices
