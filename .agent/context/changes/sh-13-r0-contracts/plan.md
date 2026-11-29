# Plan SH-13

Zatwierdzenie specyfikacji i wykonania: koordynator, bieżąca rozmowa.
Cel: wykonalne kontrakty bez pipeline'u. Stack: Pydantic, SQLite, pytest.
Spec: spec.md; ograniczenia i ryzyka: spec.md / Akceptacja i ryzyka.

- [x] Test czerwony importu modeli; modele chunka i indeksowania, fake.
- [x] DDL dwóch tabel, testy FK i statusów; deklaracja kolekcji Qdrant.
- [x] OpenAPI ingest i uzupełnienie search; testy schematów i referencji.
- [x] pytest, ruff format/check, mypy, build; niezależny review i poprawki.
- [ ] Commit/push feat/r0-search, CI; dopiero zielone CI pozwala SH-13 Done.

Automatyczne: wszystkie powyższe kroki. Bez usług i płatnych API.
Testy ACL runtime pozostają obowiązkowe AUTH-04; fake nie dowodzi izolacji.
