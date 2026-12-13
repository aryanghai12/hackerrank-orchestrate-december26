"""Parsing and schema helpers for JSON-mode model output."""

from __future__ import annotations

import copy
import json
import re
from typing import Any

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model text, tolerating code fences and leading prose."""
    cleaned = _FENCE.sub("", text.strip())
    start = cleaned.find("{")
    if start < 0:
        raise ValueError("no JSON object in model output")
    value, _ = json.JSONDecoder().raw_decode(cleaned[start:])  # first complete object; ignore trailing text
    if not isinstance(value, dict):
        raise ValueError("model output is not a JSON object")
    return value


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Inline $ref/$defs from a pydantic JSON schema (provider schema dialects reject references)."""
    defs = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            return {k: resolve(v) for k, v in node.items() if k not in ("$defs", "title")}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    resolved: dict[str, Any] = resolve(schema)
    return resolved
