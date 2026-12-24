"""Every static docs page leads back to the documentation home page."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "docs_home_link.py"
spec = importlib.util.spec_from_file_location("docs_home_link", SCRIPT)
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)

PAGE = "<!doctype html><html><body><h1>x</h1></body></html>"


def test_nested_page_links_up_to_the_home_page(tmp_path):
    (tmp_path / "architecture").mkdir()
    page = tmp_path / "architecture" / "d.html"
    page.write_text(PAGE, encoding="utf-8")

    assert home.main(["--check"], tmp_path) == 1
    assert home.main([], tmp_path) == 0

    assert 'href="../index.html">← Dokumentacja</a>' in page.read_text(encoding="utf-8")
    assert home.main(["--check"], tmp_path) == 0


def test_running_twice_keeps_one_link(tmp_path):
    page = tmp_path / "r.html"
    once = home.add_link(PAGE, page, tmp_path)

    assert home.add_link(once, page, tmp_path) == once
    assert once.count('id="docs-home"') == 1


def test_wrong_path_fails_the_check(tmp_path):
    (tmp_path / "eval").mkdir()
    page = tmp_path / "eval" / "r.html"
    page.write_text(
        home.add_link(PAGE, tmp_path / "r.html", tmp_path), encoding="utf-8"
    )

    assert home.main(["--check"], tmp_path) == 1


def test_every_committed_page_has_the_link():
    assert home.main(["--check"]) == 0
