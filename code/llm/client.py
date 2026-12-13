"""Provider-agnostic LLM client: routes each purpose to an ordered model list with caching, pacing, retries and
spillover. Callers never see provider SDKs or keys."""

from __future__ import annotations

import logging
import time
from typing import Protocol

from config import ModelRoute, Settings
from llm.cache import ResponseCache, request_key
from llm.rate_limiter import RateLimiter
from llm.types import AllModelsUnavailable, LLMRequest, LLMResult, ProviderError, RateLimited
from llm.usage import UsageLedger

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
MAX_WAIT_S = 90.0


class Backend(Protocol):
    provider: str

    def generate(self, model: str, request: LLMRequest, temperature: float, seed: int) -> LLMResult: ...


class LLMClient:
    def __init__(self, settings: Settings, backends: dict[str, Backend], usage: UsageLedger,
                 cache_enabled: bool = True):
        self.settings = settings
        self.backends = backends
        self.usage = usage
        self.cache = ResponseCache(settings.cache_dir / "llm", enabled=cache_enabled)
        self.limiter = RateLimiter(settings.cache_dir / "quota.json", settings.limits_for)

    def _available_routes(self, request: LLMRequest) -> list[ModelRoute]:
        routes = []
        for route in self.settings.routes[request.purpose]:
            if route.provider not in self.backends or not self.settings.has_key.get(route.provider):
                continue
            routes.append(route)
        return routes

    def _key(self, route: ModelRoute, request: LLMRequest) -> str:
        return request_key(route.provider, route.model, request, self.settings.temperature, self.settings.seed)

    def generate(self, request: LLMRequest) -> LLMResult:
        routes = self._available_routes(request)
        if not routes:
            raise AllModelsUnavailable(f"no keyed model configured for purpose '{request.purpose}'")
        for route in routes:
            cached = self.cache.get(self._key(route, request))
            if cached is not None:
                self.usage.record(request.purpose, cached, route.provider, route.model, 0.0, "ok", request.case_id)
                return cached
        errors: list[str] = []
        for route in routes:
            if self.limiter.is_exhausted(route.model):
                errors.append(f"{route.key}: daily quota used")
                continue
            if not self.limiter.fits_request(route.model, request.estimated_tokens()):
                errors.append(f"{route.key}: request larger than its per-minute token limit")
                continue
            result = self._try_route(route, request, errors)
            if result is not None:
                return result
        raise AllModelsUnavailable("; ".join(errors))

    def _try_route(self, route: ModelRoute, request: LLMRequest, errors: list[str]) -> LLMResult | None:
        backend = self.backends[route.provider]
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.limiter.acquire(route.model, request.estimated_tokens())
            started = time.monotonic()
            try:
                result = backend.generate(route.model, request, self.settings.temperature, self.settings.seed)
            except RateLimited as exc:
                self.limiter.mark_rate_limited(route.model, exc.daily, exc.detail)
                self.usage.record(request.purpose, None, route.provider, route.model,
                                  time.monotonic() - started, "rate_limited_daily" if exc.daily else "rate_limited",
                                  request.case_id)
                log.warning("429 on %s (daily=%s): %s", route.key, exc.daily, exc.detail[:200])
                if exc.daily:
                    errors.append(f"{route.key}: daily limit hit")
                    return None
                time.sleep(min(MAX_WAIT_S, exc.retry_after_s + attempt))
                continue
            except ProviderError as exc:
                self.usage.record(request.purpose, None, route.provider, route.model,
                                  time.monotonic() - started, "error", request.case_id)
                log.warning("provider error on %s: %s", route.key, exc)
                if not exc.transient:
                    errors.append(f"{route.key}: {exc}")
                    return None
                time.sleep(min(MAX_WAIT_S, 2.0**attempt))
                continue
            finish = (result.finish_reason or "STOP").upper()
            truncated = not any(ok in finish for ok in ("STOP", "TOOL_CALLS"))  # MAX_TOKENS, MALFORMED, SAFETY...
            self.usage.record(request.purpose, result, route.provider, route.model, time.monotonic() - started,
                              "truncated" if truncated else "ok", request.case_id)
            if not truncated:
                self.cache.put(self._key(route, request), result)
            return result
        errors.append(f"{route.key}: retries exhausted")
        return None


def build_client(settings: Settings, usage: UsageLedger, cache_enabled: bool = True) -> LLMClient:
    from llm.gemini_backend import GeminiBackend
    from llm.groq_backend import GroqBackend

    return LLMClient(settings, {"gemini": GeminiBackend(), "groq": GroqBackend()}, usage, cache_enabled)
