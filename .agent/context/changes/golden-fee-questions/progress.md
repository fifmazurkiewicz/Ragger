# golden-fee-questions — progress
- Plan: `generate --focus fees` (tylko type: toip, strony z tabelami; table_lookup 60% + colloquial 40%; prompt o kwotę dla NAZWANEGO produktu); zakaz pytań meta o dokument w prompcie (wszystkie typy) + odrzucenie w walidacji (`rejected["meta"]`); PROMPT_VERSION gen-v2 (-fees). Bez nowego Kind, schemat golden-v1 bez zmian.
- Risk map (impact/likelihood): wyciek kosztu przy płatnym przebiegu — medium/low (budżet i limity bez zmian, dry-run pokazuje szacunek); fałszywe odrzucenie pytania o kwotę przez filtr meta — low/medium (test negatywny); pytania meta w secie — medium/high (prompt + filtr + testy).
- Verify: ruff, mypy, pytest 230 passed/1 skipped; testy bez sieci. Dry-run na realnym korpusie niemożliwy w worktree (brak cache stron) — do wykonania w checkoucie właściciela.
- Płatny generate: NIE uruchomiony (0 USD).
