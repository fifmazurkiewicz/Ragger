"""RG-contract-v1: frozen /v1 surface and breaking-change rules."""

from __future__ import annotations

from typing import Any

FROZEN = [
    ("/v1/search", "post"),
    ("/v1/simplybot/search", "post"),
    ("/v1/answer", "post"),
    ("/v1/chunks/{chunk_id}", "get"),
]
BOUNDS_MAX = ("maximum", "maxLength", "maxItems", "exclusiveMaximum")
BOUNDS_MIN = ("minimum", "minLength", "minItems", "exclusiveMinimum")


def _resolve(node: Any, spec: dict, seen: tuple[str, ...] = ()) -> Any:
    if isinstance(node, list):
        return [_resolve(item, spec, seen) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if ref:
        if ref in seen:
            return {"$cycle": ref.rsplit("/", 1)[-1]}
        target: Any = spec
        for part in ref.removeprefix("#/").split("/"):
            target = target[part]
        return _resolve(target, spec, (*seen, ref))
    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in ("title", "description", "examples", "example", "summary"):
            continue
        if k == "properties" and isinstance(v, dict):
            # Nazwy pól (np. `title`) nie są adnotacjami: nie wolno ich odfiltrować.
            out[k] = {name: _resolve(sub, spec, seen) for name, sub in v.items()}
        else:
            out[k] = _resolve(v, spec, seen)
    return out


def snapshot(spec: dict) -> dict:
    """Normalized, ref-free view of the frozen operations (no prose)."""
    out: dict[str, Any] = {}
    for path, method in FROZEN:
        op = spec["paths"][path][method]
        out[f"{method} {path}"] = _resolve(
            {
                "parameters": [
                    {k: p.get(k) for k in ("name", "in", "required", "schema")}
                    for p in op.get("parameters", [])
                ],
                "requestBody": op.get("requestBody", {}).get("content"),
                "responses": {
                    code: r.get("content", {}) for code, r in op["responses"].items()
                },
            },
            spec,
        )
    return out


def _types(schema: dict) -> set[str]:
    t = schema.get("type")
    if t is None and "anyOf" in schema:
        t = [s.get("type", "?") for s in schema["anyOf"]]
    return set(t) if isinstance(t, list) else {t}


def breaking(old: Any, new: Any, where: str = "", request: bool = False) -> list[str]:
    """Differences that rule 2 of the policy forbids inside /v1."""
    if isinstance(old, dict) and "$cycle" in old:
        return []
    if not isinstance(old, dict):
        return [] if old == new else [f"{where}: {old!r} -> {new!r}"]
    if not isinstance(new, dict):
        return [f"{where}: removed"]
    found: list[str] = []
    for key, value in old.items():
        here = f"{where}/{key}"
        if key == "responses":
            request = False
        if key == "requestBody":
            request = True
        if key not in new:
            found.append(f"{here}: removed")
        elif key in BOUNDS_MAX and isinstance(value, (int, float)) and new[key] < value:
            found.append(f"{here}: tightened {value} -> {new[key]}")
        elif key in BOUNDS_MIN and isinstance(value, (int, float)) and new[key] > value:
            found.append(f"{here}: tightened {value} -> {new[key]}")
        elif key == "enum" and isinstance(value, list):
            lost = set(map(str, value)) - set(map(str, new[key]))
            if lost:
                found.append(f"{here}: enum values removed {sorted(lost)}")
        elif key == "required" and isinstance(value, list):
            if request:
                added = set(new[key]) - set(value)
                if added:
                    found.append(f"{here}: now required {sorted(added)}")
            else:
                lost = set(value) - set(new[key])
                if lost:
                    found.append(f"{here}: no longer guaranteed {sorted(lost)}")
        elif key == "type" and not isinstance(value, dict):
            if _types({"type": value}) != _types({"type": new[key]}):
                found.append(f"{here}: type {value} -> {new[key]}")
        elif key == "additionalProperties" and value is not False and new[key] is False:
            found.append(f"{here}: unknown properties now rejected")
        elif isinstance(value, dict):
            found += breaking(value, new[key], here, request)
        elif isinstance(value, list) and key not in ("required", "enum"):
            if value != new[key]:
                found += [f"{here}: changed {value!r} -> {new[key]!r}"]
    if request and "required" in new and "required" not in old and new["required"]:
        found.append(f"{where}/required: now required {sorted(new['required'])}")
    return found
