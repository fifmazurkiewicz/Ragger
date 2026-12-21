"""The roadmap board folds long sections so the page needs less scrolling."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "render_roadmap_kanban.py"
spec = importlib.util.spec_from_file_location("render_roadmap_kanban", SCRIPT)
board = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board)

DECISIONS = [
    dict(id="D-1", area="A", text="x", status="Przyjęta", date="2026-01-01", why="w"),
    dict(
        id="D-2", area="B", text="y", status="Do benchmarku", date="2026-01-02", why="w"
    ),
]


def test_decisions_are_a_closed_native_details_with_count():
    out = board.decisions_html(DECISIONS)
    assert out.startswith('<details class="fold" data-fold="decisions">')
    assert 'data-fold="decisions" open' not in out
    assert '<span class="chip">2</span>' in out


def test_decisions_are_grouped_into_closed_subfolds():
    out = board.decisions_html(DECISIONS)
    assert out.count('class="fold sub"') == 2
    assert "<summary>Przyjęta" in out and "<summary>Do " in out


def test_milestones_fold_is_open_by_default_and_page_has_toggle_all():
    ms = [dict(id="M1", title="t", status="Done", deps="—")]
    page = board.render(ms, [], {}, DECISIONS, [])
    assert 'data-fold="milestones" open' in page
    assert 'id="foldall"' in page and "roadmap-folds" in page
    assert 'href="roadmap-phases.html"' in page
