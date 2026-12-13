"""Groq backend (OpenAI-compatible chat completions). Used for the independent judge and as a last resort."""

from __future__ import annotations

import base64
import json
import os
import threading
from typing import Any

import groq

from llm.types import LLMRequest, LLMResult, Message, ProviderError, RateLimited, ToolCall

_MAX_IMAGES = 3


class GroqBackend:
    provider = "groq"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: groq.Groq | None = None

    def _get_client(self) -> groq.Groq:
        with self._lock:  # one shared client: a discarded client closes the shared HTTP pool
            if self._client is None:
                self._client = groq.Groq(api_key=os.environ["GROQ_API_KEY"])
            return self._client

    @staticmethod
    def _messages(request: LLMRequest) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": request.system}]
        for msg in request.messages:
            if msg.role == "tool":
                out += [{"role": "tool", "tool_call_id": r.call_id, "content": r.content} for r in msg.tool_results]
                if msg.text:
                    out.append({"role": "user", "content": msg.text})
            elif msg.role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": msg.text or ""}
                if msg.tool_calls:
                    entry["tool_calls"] = [{"id": c.id, "type": "function",
                                            "function": {"name": c.name, "arguments": json.dumps(c.args)}}
                                           for c in msg.tool_calls]
                out.append(entry)
            else:
                images = [p for p in msg.media if p.mime_type.startswith("image/")][:_MAX_IMAGES]
                if images:
                    content: Any = [{"type": "text", "text": msg.text or ""}] + [
                        {"type": "image_url", "image_url": {
                            "url": f"data:{p.mime_type};base64,{base64.b64encode(p.data).decode()}"}}
                        for p in images]
                else:
                    content = msg.text or ""
                out.append({"role": "user", "content": content})
        return out

    def generate(self, model: str, request: LLMRequest, temperature: float, seed: int) -> LLMResult:
        kwargs: dict[str, Any] = {"model": model, "messages": self._messages(request), "temperature": temperature,
                                  "seed": seed, "max_tokens": request.max_output_tokens}
        if request.tools:
            kwargs["tools"] = [{"type": "function", "function": t} for t in request.tools]
            if request.allowed_tools and len(request.allowed_tools) == 1:
                kwargs["tool_choice"] = {"type": "function", "function": {"name": request.allowed_tools[0]}}
            elif request.allowed_tools:
                kwargs["tool_choice"] = "required"
        if request.json_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        if request.thinking_level and model.startswith("openai/gpt-oss"):
            kwargs["reasoning_effort"] = {"MINIMAL": "low", "LOW": "low", "MEDIUM": "medium"}.get(
                request.thinking_level, "high")
        try:
            response = self._get_client().chat.completions.create(**kwargs)
        except groq.RateLimitError as exc:
            headers = exc.response.headers
            retry = float(headers.get("retry-after", "30") or 30)
            daily = headers.get("x-ratelimit-remaining-requests") == "0" or "per day" in str(exc).lower()
            raise RateLimited(retry, daily, f"groq {model} 429: {str(exc)[:300]}") from exc
        except (groq.APIConnectionError, groq.InternalServerError) as exc:
            raise ProviderError(f"groq {model}: {exc}", transient=True) from exc
        except groq.APIStatusError as exc:
            raise ProviderError(f"groq {model} {exc.status_code}: {str(exc)[:300]}", transient=False) from exc
        choice = response.choices[0]
        calls = [ToolCall(id=c.id, name=c.function.name, args=json.loads(c.function.arguments or "{}"))
                 for c in (choice.message.tool_calls or [])]
        text = choice.message.content or ""
        usage = response.usage
        return LLMResult(
            text=text, tool_calls=calls, provider="groq", model=model,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0, thinking_tokens=0,
            assistant_message=Message(role="assistant", text=text or None, tool_calls=calls),
            finish_reason=choice.finish_reason,
        )
