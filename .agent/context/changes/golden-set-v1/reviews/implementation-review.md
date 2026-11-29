# Implementation review — golden-set-v1 (round 1, 2026-11-29)

Reviewer: fresh, independent general-purpose agent (read-only), same session tools.
Graft unavailable. Checks the reviewer ran: pytest (66), mypy strict, ruff, `uv lock --check`.
Outcome of round 1: **revise** → all findings fixed (see `review-decisions.md`).

| # | Severity | Finding |
|---|---|---|
| 1 | should-fix | Generator stuck on an impossible kind (comparison with one bank) burns paid calls |
| 2 | should-fix | 401/402/429 retried silently up to `max_calls` |
| 3 | should-fix | `generate` and `review` overwrite each other's writes; generate saved only at the end |
| 4 | should-fix | Saving an edit of an accepted case skipped validation |
| 5 | should-fix | Host header not checked (DNS rebinding could read `/api/state`, `/api/page`) |
| 6 | should-fix | Malformed `candidates.yaml` read as empty and then overwritten |
| 7 | nit | Non-numeric Content-Length / non-string `yaml` crash the handler |
| 8 | nit | `promote` silently overwrites published `golden-v1.yaml` |
| 9 | nit | XSS test was only a static search of the HTML |
| 10 | nit | Plan says ids unique across candidates and golden set; code checked candidates only |

Verified OK by reviewer: atomic writes, manifest-only `/api/page`, 127.0.0.1 bind,
JSON + Origin CSRF guard, no key in errors, CI validate loop keeps exit status,
G1/G2/G3/G5/G7 behavioral depth.


## Handoff R0 — 2026-11-29

Niezależny przegląd przez świeżego agenta (read-only), zakres: diff względem HEAD
po scaleniu PR #1 oraz nowe `docs/architecture/r0-target.*`.
Jedno ustalenie low: pusta linia oddzielała QA-24 od tabeli roadmapy.
Poprawione (REV-011); wynik: **approve**. Brak zmian implementacji IDX/API/compose.
Decyzje Q-49/Q-50 i D-112…D-117 zgodne z handoff; Q-48/D-118 zachowane.
Archify validate/deliver/check/browser-check PASS po ponowieniu poza sandboxem;
bez ręcznej oceny wizualnej. `git diff --check` i regeneracja roadmapy PASS.
Graft niedostępny (Permission denied). Brak dedykowanego checka formatowania docs.
