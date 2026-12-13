"""Gemini API backend (also serves Gemma models hosted on the Gemini API)."""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from llm.types import LLMRequest, LLMResult, Message, ProviderError, RateLimited, ToolCall

try:  # newer google-genai releases send requests through the httpx2 fork
    import httpx2

    _TRANSPORT_ERRORS: tuple[type[Exception], ...] = (httpx.HTTPError, httpx2.HTTPError)
except ImportError:  # pragma: no cover - depends on the installed SDK
    _TRANSPORT_ERRORS = (httpx.HTTPError,)

_STATE_KEY = "gemini_content_json"
REQUEST_TIMEOUT_MS = 180_000


def _is_gemma(model: str) -> bool:
    return model.startswith("gemma")


def _retry_delay_s(details: Any) -> float:
    text = json.dumps(details) if details else ""
    match = re.search(r'"retryDelay":\s*"([\d.]+)s"', text)
    return float(match.group(1)) if match else 30.0


def _is_daily(details: Any) -> bool:
    return "PerDay" in json.dumps(details) if details else False


class GeminiBackend:
    provider = "gemini"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        with self._lock:  # one shared client: a discarded client closes the shared HTTP pool
            if self._client is None:
                self._client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                                            http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS))
            return self._client

    def list_models(self) -> list[str]:
        return [m.name or "" for m in self._get_client().models.list()]

    @staticmethod
    def _contents(request: LLMRequest, model: str) -> list[types.Content]:
        contents: list[types.Content] = []
        for i, msg in enumerate(request.messages):
            if msg.role == "assistant" and msg.provider_state and _STATE_KEY in msg.provider_state:
                contents.append(types.Content.model_validate_json(msg.provider_state[_STATE_KEY]))
            elif msg.role == "assistant":
                parts = [types.Part.from_text(text=msg.text)] if msg.text else []
                parts += [types.Part(function_call=types.FunctionCall(id=c.id, name=c.name, args=c.args))
                          for c in msg.tool_calls]
                contents.append(types.Content(role="model", parts=parts))
            elif msg.role == "tool":
                parts = [types.Part(function_response=types.FunctionResponse(
                    id=r.call_id, name=r.name, response={"result": r.content})) for r in msg.tool_results]
                if msg.text:
                    parts.append(types.Part.from_text(text=msg.text))
                contents.append(types.Content(role="user", parts=parts))
            else:
                text = msg.text or ""
                if i == 0 and _is_gemma(model) and request.system:
                    text = f"{request.system}\n\n{text}"
                parts = [types.Part.from_bytes(data=p.data, mime_type=p.mime_type) for p in msg.media]
                parts.append(types.Part.from_text(text=text))
                contents.append(types.Content(role="user", parts=parts))
        return contents

    @staticmethod
    def _config(request: LLMRequest, model: str, temperature: float, seed: int) -> types.GenerateContentConfig:
        config: dict[str, Any] = {"temperature": temperature, "seed": seed,
                                  "max_output_tokens": request.max_output_tokens}
        if not _is_gemma(model):
            config["system_instruction"] = request.system
        if request.thinking_level:
            config["thinking_config"] = types.ThinkingConfig(thinking_level=types.ThinkingLevel(request.thinking_level))
        if request.tools:
            config["tools"] = [types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"],
                                          parameters_json_schema=t["parameters"]) for t in request.tools])]
            modes = types.FunctionCallingConfigMode
            mode = modes.ANY if request.allowed_tools else modes.AUTO
            config["tool_config"] = types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode=mode, allowed_function_names=request.allowed_tools))
        if request.json_schema is not None and not _is_gemma(model):
            config["response_mime_type"] = "application/json"
            config["response_json_schema"] = request.json_schema
        return types.GenerateContentConfig(**config)

    def generate(self, model: str, request: LLMRequest, temperature: float, seed: int) -> LLMResult:
        try:
            response = self._get_client().models.generate_content(
                model=model, contents=self._contents(request, model),
                config=self._config(request, model, temperature, seed))
        except errors.ClientError as exc:
            if exc.code == 429:
                raise RateLimited(_retry_delay_s(exc.details), _is_daily(exc.details),
                                  f"gemini {model} 429: {exc.message} {json.dumps(exc.details)[:400]}") from exc
            raise ProviderError(f"gemini {model} {exc.code}: {exc.message}", transient=False) from exc
        except errors.ServerError as exc:
            raise ProviderError(f"gemini {model} {exc.code}: {exc.message}", transient=True) from exc
        except _TRANSPORT_ERRORS as exc:
            raise ProviderError(f"gemini {model} transport error: {exc}", transient=True) from exc
        return self._result(response, model)

    @staticmethod
    def _result(response: types.GenerateContentResponse, model: str) -> LLMResult:
        candidate = response.candidates[0] if response.candidates else None
        if candidate is None or candidate.content is None:
            reason = getattr(candidate, "finish_reason", None) if candidate else "no candidate"
            raise ProviderError(f"gemini {model}: empty response ({reason})", transient=True)
        parts = candidate.content.parts or []
        text = "".join(p.text for p in parts if p.text and not p.thought)
        calls = [ToolCall(id=p.function_call.id or f"call_{i}", name=p.function_call.name or "",
                          args=dict(p.function_call.args or {}))
                 for i, p in enumerate(parts) if p.function_call]
        usage = response.usage_metadata
        message = Message(role="assistant", text=text or None, tool_calls=calls,
                          provider_state={_STATE_KEY: candidate.content.model_dump_json(exclude_none=True)})
        return LLMResult(
            text=text, tool_calls=calls, provider="gemini", model=model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
            thinking_tokens=(usage.thoughts_token_count or 0) if usage else 0,
            assistant_message=message,
            finish_reason=str(candidate.finish_reason) if candidate.finish_reason else None,
        )
