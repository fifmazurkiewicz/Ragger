"""Decode the OTLP/HTTP JSON that LangfuseTracer sends, for assertions."""

import json

PREFIX = "langfuse.observation."


def _value(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def events(content: bytes) -> list[dict]:
    """Root span → "trace-create"; others → "span-create"/"generation-create"."""
    (resource,) = json.loads(content)["resourceSpans"]
    (scope,) = resource["scopeSpans"]
    decoded = []
    for span in scope["spans"]:
        attrs = {a["key"]: next(iter(a["value"].values())) for a in span["attributes"]}
        root = "parentSpanId" not in span
        body = {
            "id": span["traceId"] if root else span["spanId"],
            "traceId": span["traceId"],
            "name": span["name"],
            "startTime": int(span["startTimeUnixNano"]),
            "endTime": int(span["endTimeUnixNano"]),
            "metadata": {
                k.removeprefix(PREFIX + "metadata."): _value(v)
                for k, v in attrs.items()
                if k.startswith(PREFIX + "metadata.")
            },
        }
        for key in ("input", "output"):
            if PREFIX + key in attrs:
                body[key] = _value(attrs[PREFIX + key])
        body["trace"] = {
            k: [v["stringValue"] for v in val["values"]] if k.endswith(".tags") else val
            for k, val in attrs.items()
            if k.startswith(("langfuse.session", "langfuse.user", "langfuse.trace."))
        }
        for key, name in (
            ("model.name", "model"),
            ("prompt.name", "promptName"),
            ("prompt.version", "promptVersion"),
            ("level", "level"),
        ):
            if PREFIX + key in attrs:
                body[name] = attrs[PREFIX + key]
        for key, name in (
            ("usage_details", "usageDetails"),
            ("cost_details", "costDetails"),
        ):
            if PREFIX + key in attrs:
                body[name] = json.loads(attrs[PREFIX + key])
        kind = "trace" if root else attrs[PREFIX + "type"]
        decoded.append({"type": f"{kind}-create", "body": body})
    return decoded
