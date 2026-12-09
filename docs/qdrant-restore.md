# Odtworzenie kolekcji na pojedynczym węźle

Polecenia wykonuj w katalogu backend. Ustaw QURL na adres właściwego węzła.
Plik snapshotu zawiera treść dokumentów oraz metadane dostępu. Wybierz prywatny katalog kopii.

1. Przed pierwszym wdrożeniem z aliasem przypisz odrębną nazwę (np. chunks_live) do bieżącej fizycznej kolekcji przez polecenie switch. Ustaw QDRANT_COLLECTION_ALIAS=chunks_live we wszystkich procesach backendu i CLI przy ich następnym wdrożeniu. Sprawdź odczyt przez alias. Kolejne przełączenia odbywają się bez restartu.
2. Wstrzymaj zapisy ingestu, usuwania i purge od momentu wykonania kopii do zakończenia podmiany albo uzgodnij wszystkie późniejsze zmiany przed przełączeniem. Odczyty mogą działać w trakcie tej operacji. Zachowaj zgodną kopię słownika BM25, SQLite i PDF-ów z tego samego punktu w czasie.
3. Wykonaj backup fizycznej kolekcji, a następnie restore. Każdy restore wypisze nową fizyczną nazwę z UUID. Zachowaj poprzednią nazwę z GET /aliases na potrzeby rollbacku.

```sh
uv run python -m ragger.qdrant_ops --url "$QURL" backup "$SOURCE" "$BACKUP_DIR"
uv run python -m ragger.qdrant_ops --url "$QURL" restore "$SNAPSHOT" chunks_restored
```

4. Sprawdź liczbę punktów (POST /collections/{collection}/points/count z exact=true), wybrane punkty z payloadem i aktualność praw dostępu. Porównaj z zapisem stanu w chwili backupu. Zweryfikuj wyniki reprezentatywnego zapytania. Wykonuj jedną operację administracyjną naraz.
5. Przełącz alias i sprawdź odczyt przez aplikację. Przed wznowieniem zapisów możesz cofnąć operację tym samym poleceniem z poprzednią nazwą. Po wznowieniu zapisów rollback wymaga uzgodnienia zmian z obu kolekcji.

```sh
uv run python -m ragger.qdrant_ops --url "$QURL" switch chunks_live "$RESTORED"
```

Kopia serwerowa i pobrany plik pozostają do dyspozycji operatora. Procedura dotyczy jednowęzłowego wdrożenia Raggera. [Dokumentacja snapshotów Qdrant](https://qdrant.tech/documentation/operations/snapshots/)
