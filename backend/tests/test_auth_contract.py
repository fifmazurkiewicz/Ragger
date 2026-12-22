"""Kontrakt aplikacja → grupy → klucz na publicznym OpenAPI (docs/api).

Bez uruchamiania backendu. Źródła oczekiwań: docs/api/admin.openapi.yaml
(D-12, D-120, AUTH-01/06) i search.openapi.yaml. Zgodność z implementacją
(#12) sprawdzi test runtime, gdy trasy admina zostaną zamontowane.
"""

from pathlib import Path

import pytest
import yaml

API = Path(__file__).resolve().parents[2] / "docs/api"
METHODS = ("get", "put", "post", "patch", "delete")


def load(name):
    return yaml.safe_load((API / f"{name}.openapi.yaml").read_text())


@pytest.fixture(scope="module")
def admin():
    return load("admin")


@pytest.fixture(scope="module")
def search():
    return load("search")


def operations(spec):
    for path, item in spec["paths"].items():
        for method in METHODS:
            if method in item:
                yield path, method, item[method]


def refs(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "$ref":
                yield child
            else:
                yield from refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from refs(child)


def resolve(spec, ref):
    assert ref.startswith("#/"), f"tylko lokalne $ref: {ref}"
    node = spec
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def test_every_admin_reference_resolves(admin):
    for ref in refs(admin):
        assert resolve(admin, ref)


def test_admin_operations_require_session_and_document_unauthorized(admin):
    assert admin["security"] == [{"session": []}]
    for path, method, op in operations(admin):
        assert "401" in op["responses"], f"{method} {path} bez 401"
        assert "security" not in op or op["security"], f"{method} {path} wyłącza auth"


def test_application_to_groups_is_expressible_and_fail_closed(admin):
    schemas = admin["components"]["schemas"]
    group_ids = schemas["GroupIds"]
    assert group_ids["minItems"] == 1 and group_ids["uniqueItems"] is True
    assert schemas["KeyCreate"]["required"] == ["app_name", "group_ids"]
    assert schemas["KeyCreate"]["properties"]["group_ids"] == {
        "$ref": "#/components/schemas/GroupIds"
    }
    assert set(schemas["Application"]["required"]) >= {"app_name", "groups"}
    put = admin["paths"]["/v1/admin/keys/{key_id}/groups"]["put"]
    body = put["requestBody"]["content"]["application/json"]["schema"]
    assert body["required"] == ["group_ids"]
    assert {"401", "404", "409", "422"} <= set(put["responses"])


def test_scopes_match_issued_key_model(admin):
    assert admin["components"]["schemas"]["Scope"]["enum"] == [
        "read",
        "write",
        "groups",
        "logs",
    ]
    assert admin["components"]["schemas"]["KeyCreate"]["properties"]["scopes"][
        "default"
    ] == ["read"]


def test_secret_key_value_appears_only_in_issue_and_rotate_responses(admin):
    schemas = admin["components"]["schemas"]
    secret_names = {"key", "key_hash", "hash", "secret", "pepper"}
    assert not secret_names & set(schemas["KeyInfo"]["properties"])
    assert schemas["KeyInfo"]["additionalProperties"] is False
    assert "key" in schemas["IssuedKey"]["allOf"][1]["properties"]

    issuing = set()
    for path, method, op in operations(admin):
        for ref in refs(op):
            if ref == "#/components/schemas/IssuedKey":
                issuing.add((path, method))
    assert issuing == {
        ("/v1/admin/keys", "post"),
        ("/v1/admin/keys/{key_id}/rotate", "post"),
    }
    for name, schema in schemas.items():
        if name != "IssuedKey":
            assert not secret_names & set(schema.get("properties", {})), name


def test_key_id_format_is_identical_for_path_and_schema(admin):
    path_pattern = admin["components"]["parameters"]["KeyId"]["schema"]["pattern"]
    assert (
        path_pattern
        == admin["components"]["schemas"]["KeyInfo"]["properties"]["key_id"]["pattern"]
    )


def test_admin_errors_use_error_schema_without_echoed_input(admin):
    schemas = admin["components"]["schemas"]
    assert set(schemas["Error"]["properties"]) == {"error", "detail"}
    for path, method, op in operations(admin):
        for code, response in op["responses"].items():
            if int(code) < 400:
                continue
            target = response
            if "$ref" in response:
                target = resolve(admin, response["$ref"])
            schema = target["content"]["application/json"]["schema"]
            assert schema == {"$ref": "#/components/schemas/Error"}, (
                f"{method} {path} {code}"
            )


def test_revoke_and_rotate_contract(admin):
    revoke = admin["paths"]["/v1/admin/keys/{key_id}/revoke"]["post"]
    assert "204" in revoke["responses"] and "404" in revoke["responses"]
    rotate = admin["paths"]["/v1/admin/keys/{key_id}/rotate"]["post"]
    grace = rotate["requestBody"]["content"]["application/json"]["schema"][
        "properties"
    ]["grace_seconds"]
    assert grace["minimum"] == 0 and grace["maximum"] > 0
    assert "409" in rotate["responses"]


def test_search_declares_bearer_api_key_and_auth_failures(search):
    scheme = search["components"]["securitySchemes"]["ApiKeyBearer"]
    assert (scheme["type"], scheme["scheme"]) == ("http", "bearer")
    assert "apiKey" not in search["components"]["securitySchemes"]
    responses = search["paths"]["/v1/search"]["post"]["responses"]
    assert {"401", "403", "429"} <= set(responses)
    retry = responses["429"]["headers"]["Retry-After"]["schema"]
    assert retry["type"] == "integer" and retry["minimum"] == 1


def test_search_forbidden_group_names_requested_group_without_query(search):
    schemas = search["components"]["schemas"]
    log = schemas["SecurityLog"]
    assert "requested_group_id" in log["properties"]
    assert not {"query", "text", "headers", "key", "api_key"} & set(log["properties"])
