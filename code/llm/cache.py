"""Disk cache for LLM responses keyed by SHA-256 of the full request, so reruns cost zero calls."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from llm.types import LLMRequest, LLMResult, Message, ToolCall


def _message_key(message: Message) -> dict[str, Any]:
    return {
        "role": message.role,
        "text": message.text,
        "tool_calls": [asdict(c) for c in message.tool_calls],
        "tool_results": [asdict(r) for r in message.tool_results],
        "media": [p.sha256 for p in message.media],
    }


def request_key(provider: str, model: str, request: LLMRequest, temperature: float, seed: int) -> str:
    payload = {
        "provider": provider,
        "model": model,
        "purpose": request.purpose,
        "prompt_version": request.prompt_version,
        "system": request.system,
        "messages": [_message_key(m) for m in request.messages],
        "tools": request.tools,
        "allowed_tools": request.allowed_tools,
        "json_schema": request.json_schema,
        "max_output_tokens": request.max_output_tokens,
        "thinking_level": request.thinking_level,
        "temperature": temperature,
        "seed": seed,
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class ResponseCache:
    def __init__(self, root: Path, enabled: bool = True):
        self._root = root
        self.enabled = enabled

    def _path(self, key: str) -> Path:
        return self._root / key[:2] / f"{key}.json"

    def get(self, key: str) -> LLMResult | None:
        path = self._path(key)
        if not self.enabled or not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        message = Message(**{**raw["assistant_message"],
                             "tool_calls": [ToolCall(**c) for c in raw["assistant_message"]["tool_calls"]],
                             "tool_results": [], "media": []})
        return LLMResult(**{**raw, "tool_calls": [ToolCall(**c) for c in raw["tool_calls"]],
                            "assistant_message": message, "cached": True})

    def put(self, key: str, result: LLMResult) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(result)
        data["cached"] = False
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
