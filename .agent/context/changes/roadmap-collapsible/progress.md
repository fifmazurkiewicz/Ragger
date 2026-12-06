# roadmap-collapsible — progress

Request: collapsible sections on the roadmap board (renderer only; roadmap content unchanged).

- [x] Decisions: native `<details>`, closed by default, count in summary; sub-groups by status (areas too fragmented: ~80 distinct).
- [x] Milestones: `<details open>`, count in summary.
- [x] State per section in localStorage (`roadmap-folds`); "Rozwiń/Zwiń wszystko" button.
- [x] a11y: native details, visible focus, 44px summary/button; no new deps; Kanban cards untouched.
- [x] Re-rendered docs/roadmap-kanban.html; test `backend/tests/test_roadmap_kanban_render.py` (3 pass); ruff clean.
- Risk: low (cosmetic, derived view). roadmap_server.py imports the renderer; no change needed.
