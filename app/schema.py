"""Strict JSON Schema for the prefill output contract.

The schema is **generated from the dictionary**, not hand-maintained: the eight category keys
and the 24 industry tags come from ``config/taxonomy.yaml``. That is what makes the prompt, the
schema and the output guardrail one contract instead of three copies that drift apart.

What the schema enforces (JSON Schema 2020-12):

* exactly the ten output fields, no additional properties;
* every field required — a partial object is not accepted;
* ``category`` is one of the eight dictionary keys, ``industry_tags`` are dictionary values,
  at most five and unique;
* ``title`` ≤ 30 characters, ``description`` ≤ 400;
* a resource draft (``type`` supply/demand) carries a category and a 150–400 character
  description and no ``reject_reason``;
* a rejection (``type: null``) carries a ``reject_reason`` and empty content;
* a degraded draft (the second schema failure) carries only the member's first 30 characters as
  ``title``, no ``reject_reason`` and no other content.

``scripts/export_schema.py`` writes this to ``docs/schema.json``; the model adapter also puts
the same JSON into the system prompt, so the model is asked for exactly what is checked.
"""

from __future__ import annotations

from typing import Any

from .models import (
    MAX_DESCRIPTION,
    MAX_TAGS,
    MAX_TITLE,
    MIN_DESCRIPTION,
    REJECT_REASONS,
)
from .taxonomy import Taxonomy

SCHEMA_URI = "https://json-schema.org/draft/2020-12/schema"


def build_schema(taxonomy: Taxonomy) -> dict[str, Any]:
    categories = list(taxonomy.category_keys())
    tags = list(taxonomy.tag_names())
    reject_reasons = list(REJECT_REASONS)
    fields = [
        "type",
        "category",
        "title",
        "description",
        "industry_tags",
        "expire_days",
        "confidence",
        "missing_fields",
        "reject_reason",
        "degraded",
    ]
    return {
        "$schema": SCHEMA_URI,
        "title": "PrefillResult",
        "description": "Editable draft returned by the one-line prefill. Never published directly.",
        "type": "object",
        "additionalProperties": False,
        "required": fields,
        "properties": {
            "type": {"anyOf": [{"enum": ["supply", "demand"]}, {"type": "null"}]},
            "category": {"anyOf": [{"enum": categories}, {"type": "null"}]},
            "title": {"type": "string", "maxLength": MAX_TITLE},
            "description": {"type": "string", "maxLength": MAX_DESCRIPTION},
            "industry_tags": {
                "type": "array",
                "maxItems": MAX_TAGS,
                "uniqueItems": True,
                "items": {"enum": tags},
            },
            "expire_days": {"enum": [30, 60, 90]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "missing_fields": {
                "type": "array",
                "maxItems": len(fields),
                "uniqueItems": True,
                "items": {"type": "string"},
            },
            "reject_reason": {"anyOf": [{"enum": reject_reasons}, {"type": "null"}]},
            "degraded": {"type": "boolean"},
        },
        "allOf": [
            {
                "if": {"properties": {"type": {"type": "null"}}, "required": ["type"]},
                "then": {
                    "properties": {
                        "category": {"type": "null"},
                        "industry_tags": {"maxItems": 0},
                    },
                    "anyOf": [
                        {
                            "properties": {
                                "degraded": {"const": False},
                                "reject_reason": {"enum": reject_reasons},
                                "title": {"const": ""},
                                "description": {"const": ""},
                            },
                            "required": ["degraded", "reject_reason"],
                        },
                        {
                            "properties": {
                                "degraded": {"const": True},
                                "reject_reason": {"type": "null"},
                                "title": {"minLength": 1, "maxLength": MAX_TITLE},
                                "description": {"const": ""},
                            },
                            "required": ["degraded", "reject_reason", "title"],
                        },
                    ],
                },
            },
            {
                "if": {"properties": {"type": {"enum": ["supply", "demand"]}}, "required": ["type"]},
                "then": {
                    "properties": {
                        "category": {"enum": categories},
                        "title": {"minLength": 1, "maxLength": MAX_TITLE},
                        "description": {"minLength": MIN_DESCRIPTION, "maxLength": MAX_DESCRIPTION},
                        "degraded": {"const": False},
                        "reject_reason": {"type": "null"},
                    },
                    "required": ["category", "description", "reject_reason"],
                },
            },
        ],
    }
