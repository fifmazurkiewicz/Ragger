"""RG-client-onboarding: polecenia z instrukcji istnieją w CLI (brak dryfu)."""

import re
import shlex
from pathlib import Path

import pytest

from ragger.cli import _parser

DOC = Path(__file__).parents[2] / "docs/client-onboarding.md"


def _commands() -> list[list[str]]:
    found = []
    for line in DOC.read_text().splitlines():
        match = re.match(r"\s*uv run ragger-admin (.+?)(\s+#.*)?$", line)
        if match:
            found.append(shlex.split(match.group(1)))
    return found


def test_doc_has_the_onboarding_steps():
    assert len(_commands()) >= 6


@pytest.mark.parametrize("argv", _commands(), ids=lambda a: " ".join(a[:3]))
def test_every_documented_admin_command_parses(argv):
    _parser().parse_args(argv)


def test_doc_never_contains_a_real_looking_key():
    assert not re.search(r"rgr_[0-9a-f]{16}\.", DOC.read_text())
