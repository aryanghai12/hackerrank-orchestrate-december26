"""Per-model request and token pacing with persisted daily counters.

Gemini daily quotas reset at midnight Pacific; the same day key is used for every provider (Groq reports its
own remaining counts in headers, which the backend turns into a daily RateLimited error when exhausted).
"""

from __future__ import annotations

import fcntl
import json
import threading
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from config import ModelLimits

PACIFIC = ZoneInfo("America/Los_Angeles")


def quota_day() -> str:
    return datetime.now(PACIFIC).date().isoformat()


class RateLimiter:
    def __init__(self, state_path: Path, limits_for: Any):
        self._path = state_path
        self._limits_for = limits_for
        self._lock = threading.Lock()
        self._requests: dict[str, deque[float]] = {}
        self._tokens: dict[str, deque[tuple[float, int]]] = {}
        self._state: dict[str, dict[str, Any]] = (
            json.loads(state_path.read_text()) if state_path.exists() else {}
        )

    def _day_state(self, model: str) -> dict[str, Any]:
        day = quota_day()
        state = self._state.get(model)
        if state is None or state.get("day") != day:
            state = {"day": day, "requests": 0, "exhausted": False, "first_429": None}
            self._state[model] = state
        return state

    @contextmanager
    def _shared_state(self) -> Iterator[None]:
        """Reload, update and save the day counters under a file lock (several processes may share them)."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with (self._path.with_suffix(".lock")).open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self._path.exists():
                self._state = json.loads(self._path.read_text() or "{}")
            yield
            self._path.write_text(json.dumps(self._state, indent=1))

    def limits(self, model: str) -> ModelLimits:
        limits: ModelLimits = self._limits_for(model)
        return limits

    def requests_today(self, model: str) -> int:
        return int(self._day_state(model)["requests"])

    def remaining_today(self, model: str) -> int:
        state = self._day_state(model)
        return 0 if state["exhausted"] else max(0, self.limits(model).rpd - int(state["requests"]))

    def is_exhausted(self, model: str) -> bool:
        return self.remaining_today(model) <= 0

    def fits_request(self, model: str, estimated_tokens: int) -> bool:
        return estimated_tokens <= self.limits(model).tpm

    def acquire(self, model: str, estimated_tokens: int) -> None:
        """Block until a request of this size fits the per-minute windows, then count it."""
        limits = self.limits(model)
        estimated_tokens = min(estimated_tokens, limits.tpm)
        while True:
            with self._lock:
                wait = self._reserve(model, limits, estimated_tokens)
            if wait <= 0:
                break
            time.sleep(wait)
        with self._lock, self._shared_state():
            state = self._day_state(model)
            state["requests"] = int(state["requests"]) + 1

    def _reserve(self, model: str, limits: ModelLimits, estimated_tokens: int) -> float:
        """Record the request if it fits the per-minute windows (returns 0), else return seconds to wait."""
        reqs = self._requests.setdefault(model, deque())
        toks = self._tokens.setdefault(model, deque())
        now = time.monotonic()
        while reqs and now - reqs[0] >= 60:
            reqs.popleft()
        while toks and now - toks[0][0] >= 60:
            toks.popleft()
        request_full = len(reqs) >= limits.rpm
        tokens_full = sum(t for _, t in toks) + estimated_tokens > limits.tpm
        if not request_full and not tokens_full:
            reqs.append(now)
            toks.append((now, estimated_tokens))
            return 0.0
        blockers = ([reqs[0]] if request_full and reqs else []) + ([toks[0][0]] if tokens_full and toks else [])
        oldest = min(blockers) if blockers else now
        return max(0.5, 60 - (now - oldest) + 0.25)

    def mark_rate_limited(self, model: str, daily: bool, detail: str) -> None:
        with self._lock, self._shared_state():
            state = self._day_state(model)
            if state["first_429"] is None:
                state["first_429"] = {"at": datetime.now(PACIFIC).isoformat(), "daily": daily,
                                      "detail": detail[:500]}
            if daily:
                state["exhausted"] = True

    def snapshot(self) -> dict[str, Any]:
        return {m: {**self._day_state(m), "rpd": self.limits(m).rpd} for m in list(self._state)}
