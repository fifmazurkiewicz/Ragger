# Przegląd F1

Niezależny przegląd względem `5af67d9` objął ACL sesji i kluczy, tryb
lokalny, kosz, starsze rekordy, odczyt szczegółów i kontrakt GET. Recenzent
uruchomił 15 testów katalogu. Zatwierdził implementację.

## REV-001

Wiersz API-03 w roadmapie nadal wymieniał filtr jako zaległy.
[Decyzja i weryfikacja](review-decisions.md).

Obserwacja integracyjna dla powiązanego uploadu `8bc2998`: jego tryb lokalny
dopuszcza nazwę grupy z zarezerwowanym prefiksem `user:`. Katalog rozpoznaje
takie oznaczenie jako prywatne. Zwykłe slugi i UUID grup oraz prywatny upload
sesji przeszły weryfikację.
