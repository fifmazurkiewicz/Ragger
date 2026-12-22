"""RG-CONTRACT-GOVERNANCE: kontrakt /v1 zmienia się świadomie (changelog + wersja) i
nadal spełnia to, czego używa klient SimplyBot (docs/api/consumers/simplybot.json)."""

import hashlib
import json
import re
from pathlib import Path

import yaml

DOCS = Path(__file__).parents[2] / "docs/api"
BASELINE = DOCS / "v1-baseline.json"
CHANGELOG = DOCS / "CHANGELOG.md"


def _latest_entry() -> tuple[str, str]:
    match = re.search(
        r"^## (\d+\.\d+\.\d+)\b.*\nbaseline: ([0-9a-f]{12})",
        CHANGELOG.read_text(),
        re.M,
    )
    assert match, "wpis CHANGELOG.md: nagłówek wersji i linia `baseline: <hash>`"
    return match.group(1), match.group(2)


def test_baseline_change_requires_changelog_entry() -> None:
    _version, recorded = _latest_entry()
    actual = hashlib.sha256(BASELINE.read_bytes()).hexdigest()[:12]
    assert recorded == actual, (
        f"v1-baseline.json zmieniony (sha {actual}) bez wpisu w CHANGELOG.md "
        "(dodaj wersję, opis i `baseline:`, podbij info.version)"
    )


def test_openapi_version_matches_latest_changelog_entry() -> None:
    version, _ = _latest_entry()
    info = yaml.safe_load((DOCS / "search.openapi.yaml").read_text())["info"]
    assert info["version"] == version


def test_simplybot_consumer_contract_is_still_guaranteed() -> None:
    need = json.loads((DOCS / "consumers/simplybot.json").read_text())
    op = json.loads(BASELINE.read_text())[need["operation"]]

    request = op["requestBody"]["application/json"]["schema"]
    assert set(need["request_required"]) <= set(request["required"])

    response = op["responses"]["200"]["application/json"]["schema"]
    assert set(need["response_required"]) <= set(response["required"])
    for name, kind in need["response_types"].items():
        assert response["properties"][name]["type"] == kind
    assert set(need["query_class_values"]) <= set(
        response["properties"]["query_class"]["enum"]
    )

    item = response["properties"]["results"]["items"]
    assert set(need["result_required"]) <= set(item["required"])
    for name, kind in need["result_types"].items():
        assert item["properties"][name]["type"] == kind
    source = item["properties"]["source"]
    assert set(need["source_required"]) <= set(source["required"])


def test_search_response_has_no_drex_fields_since_2_0_0():
    """RG-drop-drex-fields: removed fields must not come back by accident."""
    text = BASELINE.read_text()
    op = json.loads(text)["post /v1/search"]
    response = op["responses"]["200"]["application/json"]["schema"]
    props = response["properties"]
    assert "drex_rejected" not in props and "gemini_decisions_rejected" in props
    assert "drex_skipped" not in response["properties"]["degraded"]["items"]["enum"]
    fragment = props["results"]["items"]["properties"]["stages"]["properties"]
    assert "drex" not in fragment and "gemini_decisions" in fragment
    trace = (
        props["trace"]["anyOf"][0]["properties"]
        if "anyOf" in props["trace"]
        else props["trace"]["properties"]
    )
    assert "drex" not in trace and "drex_skipped" not in trace


def test_drex_max_is_gone_from_the_contract_since_3_0_0():
    """D-140: no Drex value or field may return to requests, events or responses."""
    assert "drex" not in BASELINE.read_text()
