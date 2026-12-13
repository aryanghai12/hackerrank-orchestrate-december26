"""Run independent pre-pass batches concurrently (calls are latency-bound; the rate limiter paces them)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TypeVar

log = logging.getLogger(__name__)
B = TypeVar("B")
R = TypeVar("R")
MAX_WORKERS = 6


def split_on_parse_error(work: Callable[[list[B]], dict[str, R]]) -> Callable[[list[B]], dict[str, R]]:
    """Wrap a batch worker: if the model's output cannot be parsed, retry the two halves as new requests."""

    def wrapped(batch: list[B]) -> dict[str, R]:
        try:
            return work(batch)
        except ValueError as exc:
            if len(batch) < 2:
                raise
            log.warning("unparseable output for a batch of %d (%s); splitting", len(batch), exc)
            middle = len(batch) // 2
            return {**wrapped(batch[:middle]), **wrapped(batch[middle:])}

    return wrapped


def run_batches(batches: list[B], work: Callable[[B], R], on_result: Callable[[R], None], label: str) -> int:
    """Apply `work` to each batch in parallel; `on_result` runs on the calling thread. Returns failed batches."""
    failed = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(work, batch): index for index, batch in enumerate(batches)}
        for future in as_completed(futures):
            try:
                on_result(future.result())
            except Exception as exc:  # noqa: BLE001 - one failed batch must not stop the pass; it is retried next run
                failed += 1
                log.error("%s batch %d failed (%s): %s", label, futures[future], type(exc).__name__, exc)
    return failed
