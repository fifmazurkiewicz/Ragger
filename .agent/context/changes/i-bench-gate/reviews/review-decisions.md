# Decyzje po implementation-review

Właściciel poprawek: Codex. Decyzja dla wszystkich pozycji: Fix now. Weryfikacja: [niezależny przegląd](implementation-review.md) kodu 9a1c7ea.

## REV-001 — Raport przy usunięciu dokumentu

Wygenerować i zachować raport przed testami i walidacją golden. Status: verified.

## REV-002 — Baza workflow_dispatch

Przy pustej bazie porównać z rodzicem HEAD. Status: verified.

## REV-003 — Propagacja błędów

Zapis do pliku przed wyświetleniem wyniku. Status: verified.

## REV-004 — Zależność CI

Przypiąć upload-artifact do SHA. Status: verified.

## REV-005 — Operacja na żywym katalogu

Przyjąć ID usuniętego lub zmienionego dokumentu przez CLI. Status: verified.

## REV-006 — Częściowy recall i granica progu

Sprawdzić wynik 1/2, równość oraz niezaliczony próg w teście. Status: verified.

## REV-007 — Błąd backendu na main

Przekazać parametr debug do prywatnego handlera. Status: verified.
