"""RG-METADATA-FILTERS: metadane dokumentu nadawane przez właściciela korpusu.

Zamknięta lista kluczy i prosty format wartości (slug): nie da się przemycić treści ani
wyrażeń filtra. Filtr tylko zawęża wyniki, nigdy nie rozszerza dostępu (ACL obowiązuje).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

ALLOWED_KEYS = ("product", "doc_type")
VALUE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")


class MetadataError(ValueError):
    pass


def validate_metadata(raw: object) -> dict[str, str]:
    if not isinstance(raw, Mapping):
        raise MetadataError("metadata must be an object")
    unknown = sorted(str(k) for k in raw if k not in ALLOWED_KEYS)
    if unknown:
        raise MetadataError(f"unknown metadata key: {unknown[0]}")
    clean: dict[str, str] = {}
    for key in ALLOWED_KEYS:
        if key in raw:
            value = raw[key]
            if not isinstance(value, str) or not VALUE_RE.fullmatch(value):
                raise MetadataError(f"invalid value for {key}")
            clean[key] = value
    return clean


def parse_metadata_json(text: str) -> dict[str, str]:
    try:
        return validate_metadata(json.loads(text))
    except json.JSONDecodeError:
        raise MetadataError("metadata must be valid JSON") from None
