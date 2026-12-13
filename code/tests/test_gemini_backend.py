"""Transport failures from the Gemini SDK must surface as transient ProviderErrors (retried, not fatal)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from llm.gemini_backend import GeminiBackend
from llm.types import LLMRequest, Message, ProviderError


def _backend_raising(exc: Exception) -> GeminiBackend:
    def boom(**_: Any) -> Any:
        raise exc

    backend = GeminiBackend()
    backend._client = SimpleNamespace(models=SimpleNamespace(generate_content=boom))  # type: ignore[assignment]
    return backend


def _request() -> LLMRequest:
    return LLMRequest(purpose="agent", system="s", messages=[Message(role="user", text="hi")], prompt_version="t")


@pytest.mark.parametrize("module_name", ["httpx", "httpx2"])
def test_disconnect_is_transient_provider_error(module_name: str) -> None:
    module = pytest.importorskip(module_name) if module_name != "httpx" else httpx
    exc = module.RemoteProtocolError("Server disconnected without sending a response.")
    with pytest.raises(ProviderError) as info:
        _backend_raising(exc).generate("gemini-x", _request(), 0.0, 1)
    assert info.value.transient
