"""Provider-neutral request/response types shared by all LLM backends."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Literal

Purpose = Literal["agent", "prepass", "vlm", "judge"]


@dataclass(frozen=True)
class MediaPart:
    mime_type: str
    data: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class ToolResult:
    call_id: str
    name: str
    content: str


@dataclass
class Message:
    role: Literal["user", "assistant", "tool"]
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    media: list[MediaPart] = field(default_factory=list)
    # Opaque provider payload replayed verbatim (e.g. Gemini thought signatures on function calls).
    provider_state: dict[str, str] | None = None


@dataclass
class LLMRequest:
    purpose: Purpose
    system: str
    messages: list[Message]
    prompt_version: str
    tools: list[dict[str, Any]] = field(default_factory=list)
    allowed_tools: list[str] | None = None
    json_schema: dict[str, Any] | None = None
    max_output_tokens: int = 4096
    # Provider thinking effort: MINIMAL, LOW, MEDIUM, HIGH; None keeps the model default.
    thinking_level: str | None = None
    case_id: str | None = None

    def estimated_tokens(self) -> int:
        """Estimated input tokens (free-tier TPM limits count input tokens)."""
        chars = len(self.system) + sum(len(m.text or "") for m in self.messages)
        chars += sum(len(r.content) for m in self.messages for r in m.tool_results)
        chars += sum(len(str(t)) for t in self.tools)
        media = sum(_media_tokens(p) for m in self.messages for p in m.media)
        return chars // 4 + media


# ~300 tokens per second of video (frames + audio); the supplied clips average ~68 KB per second.
_VIDEO_BYTES_PER_SECOND = 68_000
_VIDEO_TOKENS_PER_SECOND = 300
_IMAGE_TOKENS = 1_100


def _media_tokens(part: MediaPart) -> int:
    if part.mime_type.startswith("video/"):
        return len(part.data) * _VIDEO_TOKENS_PER_SECOND // _VIDEO_BYTES_PER_SECOND
    return _IMAGE_TOKENS


@dataclass
class LLMResult:
    text: str
    tool_calls: list[ToolCall]
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    assistant_message: Message
    cached: bool = False
    finish_reason: str | None = None


class RateLimited(Exception):
    def __init__(self, retry_after_s: float, daily: bool, detail: str):
        super().__init__(detail)
        self.retry_after_s = retry_after_s
        self.daily = daily
        self.detail = detail


class ProviderError(Exception):
    """Non-rate-limit failure from a provider (bad request, server error, malformed output)."""

    def __init__(self, detail: str, transient: bool):
        super().__init__(detail)
        self.transient = transient


class AllModelsUnavailable(Exception):
    """Every configured model for a purpose is exhausted, unkeyed, or failing."""
