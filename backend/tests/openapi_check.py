"""Minimal OpenAPI 3.1 response validator (subset used by docs/api/search.openapi.yaml):
$ref, type (incl. lists), enum, required, properties, items, anyOf, pattern, min/max,
additionalProperties=false. Enough to pin responses to the published contract."""

from __future__ import annotations

import re
from typing import Any

TYPES = {
    "string": str,
    "boolean": bool,
    "object": dict,
    "array": list,
    "null": type(None),
}


def _is(kind: str, value: Any) -> bool:
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[kind])


def validate(value: Any, schema: dict, spec: dict, where: str = "$") -> list[str]:
    if "$ref" in schema:
        node: Any = spec
        for part in schema["$ref"].removeprefix("#/").split("/"):
            node = node[part]
        return validate(value, node, spec, where)
    if "allOf" in schema:
        return [e for s in schema["allOf"] for e in validate(value, s, spec, where)]
    if "anyOf" in schema:
        options = [validate(value, s, spec, where) for s in schema["anyOf"]]
        return [] if any(not o for o in options) else options[0]
    errors: list[str] = []
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if not any(_is(k, value) for k in kinds):
            return [f"{where}: {type(value).__name__} is not {kinds}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} not in enum {schema['enum']}")
    if isinstance(value, str) and "pattern" in schema:
        if not re.search(schema["pattern"], value):
            errors.append(f"{where}: does not match {schema['pattern']}")
    if _is("number", value):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: above maximum")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        errors += [
            f"{where}.{k}: required but missing"
            for k in schema.get("required", [])
            if k not in value
        ]
        for k, v in value.items():
            if k in props:
                errors += validate(v, props[k], spec, f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}.{k}: unexpected property")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors += validate(
                    v, schema["additionalProperties"], spec, f"{where}.{k}"
                )
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += validate(item, schema["items"], spec, f"{where}[{i}]")
    return errors
