# QA-01 · postęp

Implementacja R2 w `1c27f9c` na bazie `b376c3d`. Search i Answer dzielą kod ingestii, a każdy request ma własny bufor i trace ID. Zakończono pomiary etapów, rozliczenia i identyfikację promptu. Przy braku wyniku dostawcy nie szacujemy kosztu. Odpowiedzi API nie czekają na eksport. Przerwane strumienie mogą utracić paczkę.

Testy i niezależny przegląd zakończone. Cztery uwagi naprawiono i ponownie sprawdzono. Dowody w [evidence.md](evidence.md), decyzje w [rejestrze](reviews/review-decisions.md). PR i CI śledzi GitHub na gałęzi `feat/qa01-langfuse-spans`. Scalenie należy do koordynatora.

Poza tym przyrostem pozostają grupowanie tur rozmowy, pełna treść fragmentów i odpowiedzi oraz podpięcie drex_noul i sędziów w QA-02.
