"""RG-contract-v1: CI guard against breaking changes in the frozen /v1 surface.

The baseline docs/api/v1-baseline.json is the published contract of /v1/search,
/v1/answer and /v1/chunks/{chunk_id}. Additive changes pass; anything listed in
rule 2 of docs/api/versioning.md fails. Refreshing the baseline after an additive
change: `RAGGER_UPDATE_V1_BASELINE=1 uv run pytest tests/test_v1_compat.py`.
"""

import json
import os
from pathlib import Path

import yaml
from v1_compat import FROZEN, breaking, snapshot

from ragger.main import app

DOCS = Path(__file__).parents[2] / "docs/api"
BASELINE = DOCS / "v1-baseline.json"


def test_v1_surface_has_no_breaking_change():
    current = snapshot(app.openapi())
    if os.environ.get("RAGGER_UPDATE_V1_BASELINE") == "1":
        BASELINE.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n")
    baseline = json.loads(BASELINE.read_text())
    assert breaking(baseline, current) == []


def test_baseline_covers_the_frozen_operations():
    baseline = json.loads(BASELINE.read_text())
    assert set(baseline) == {f"{m} {p}" for p, m in FROZEN}
    assert set(baseline["post /v1/answer"]["responses"]) >= {"200", "401", "429"}


def test_detector_flags_breaking_and_allows_additive_changes():
    old = {
        "post /v1/x": {
            "requestBody": {
                "application/json": {
                    "type": "object",
                    "required": ["query"],
                    "properties": {
                        "query": {"type": "string", "maxLength": 2000},
                        "top_k": {"type": "integer", "maximum": 30},
                    },
                }
            },
            "responses": {
                "200": {
                    "application/json": {
                        "type": "object",
                        "required": ["abstain"],
                        "properties": {"abstain": {"type": "boolean"}},
                    }
                }
            },
        }
    }

    def edit(fn):
        new = json.loads(json.dumps(old))
        fn(new["post /v1/x"])
        return breaking(old, new)

    req = lambda o: o["requestBody"]["application/json"]  # noqa: E731
    res = lambda o: o["responses"]["200"]["application/json"]  # noqa: E731
    assert breaking(old, old) == []
    assert edit(lambda o: req(o)["properties"].pop("top_k"))
    assert edit(lambda o: req(o)["properties"]["query"].update(maxLength=1000))
    assert edit(lambda o: req(o)["properties"]["top_k"].update(maximum=10))
    assert edit(lambda o: req(o)["required"].append("top_k"))
    assert edit(lambda o: res(o)["properties"]["abstain"].update(type="string"))
    assert edit(lambda o: res(o).update(required=[]))
    assert edit(lambda o: o["responses"].pop("200"))
    # additive: optional request field, new response field, looser limit
    assert not edit(lambda o: req(o)["properties"].update(extra={"type": "string"}))
    assert not edit(lambda o: res(o)["properties"].update(extra={"type": "string"}))
    assert not edit(lambda o: req(o)["properties"]["top_k"].update(maximum=50))
    assert not edit(lambda o: res(o).update(required=["abstain", "extra"]))


def test_search_contract_file_declares_its_version():
    info = yaml.safe_load((DOCS / "search.openapi.yaml").read_text())["info"]
    major, minor, patch = (int(part) for part in info["version"].split("."))
    assert major >= 1
    if major > 1 and minor == 0 and patch == 0:
        # A major bump (2.0.0, D-136) is a deliberate breaking release: the latest
        # changelog entry must say so, with the removed fields and the SimplyBot card.
        latest = (DOCS / "CHANGELOG.md").read_text().split("\n## ")[1]
        assert latest.startswith(info["version"]) and "ŁAMIĄCE" in latest
