"""Per-call usage ledger (JSONL) and the token/cost report required in evaluation/usage_report.md."""

from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from llm.types import LLMResult


class UsageLedger:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, purpose: str, result: LLMResult | None, provider: str, model: str, latency_s: float,
               outcome: str, case_id: str | None) -> None:
        entry = {
            "ts": time.time(),
            "purpose": purpose,
            "provider": provider,
            "model": model,
            "case_id": case_id,
            "cached": bool(result and result.cached),
            "input_tokens": result.input_tokens if result else 0,
            "output_tokens": result.output_tokens if result else 0,
            "thinking_tokens": result.thinking_tokens if result else 0,
            "latency_s": round(latency_s, 3),
            "outcome": outcome,
        }
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")


def load_entries(paths: list[Path]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for path in paths:
        if path.exists():
            entries += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return entries


def _by_purpose(entries: list[dict[str, Any]]) -> list[str]:
    stats: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for e in entries:
        if e["outcome"] == "ok" and not e["cached"]:
            row = stats[(e["purpose"], e["model"])]
            row[0] += 1
            row[1] += e["input_tokens"]
            row[2] += e["output_tokens"] + e.get("thinking_tokens", 0)
    lines = ["", "### By purpose", "", "| Purpose | Model | Live calls | Input tokens | Output tokens |",
             "| --- | --- | ---: | ---: | ---: |"]
    lines += [f"| {p} | {m} | {c} | {i:,} | {o:,} |" for (p, m), (c, i, o) in sorted(stats.items())]
    return lines


def usage_report(entries: list[dict[str, Any]], requests_in_run: int, title: str) -> str:
    """Markdown report: per-model and overall calls, tokens, averages per request, and estimated cost ($0)."""
    by_model: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for e in entries:
        if e["outcome"] != "ok":
            by_model[(e["provider"], e["model"])]["failed_calls"] += 1
            continue
        stats = by_model[(e["provider"], e["model"])]
        key = "cached_calls" if e["cached"] else "live_calls"
        stats[key] += 1
        if not e["cached"]:
            stats["input_tokens"] += e["input_tokens"]
            stats["output_tokens"] += e["output_tokens"] + e.get("thinking_tokens", 0)
    lines = [
        f"# Token usage and cost — {title}",
        "",
        f"Requests in run: **{requests_in_run}**. All models were used on free tiers, so the billed cost is **$0**; "
        "token counts are reported as the providers returned them (output includes thinking tokens). Cached "
        "calls were served from the local response cache and consumed no tokens or quota.",
        "",
        "| Provider | Model | Live calls | Cached calls | Failed calls | Input tokens | Output tokens "
        "| Total tokens | Est. cost |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    totals: dict[str, int] = defaultdict(int)
    for (provider, model), stats in sorted(by_model.items()):
        total = stats["input_tokens"] + stats["output_tokens"]
        for k in ("live_calls", "cached_calls", "failed_calls", "input_tokens", "output_tokens"):
            totals[k] += stats[k]
        lines.append(f"| {provider} | {model} | {stats['live_calls']} | {stats['cached_calls']} | "
                     f"{stats['failed_calls']} | {stats['input_tokens']:,} | {stats['output_tokens']:,} | "
                     f"{total:,} | $0.00 |")
    grand = totals["input_tokens"] + totals["output_tokens"]
    lines.append(f"| **All** | | **{totals['live_calls']}** | **{totals['cached_calls']}** | "
                 f"**{totals['failed_calls']}** | **{totals['input_tokens']:,}** | **{totals['output_tokens']:,}** | "
                 f"**{grand:,}** | **$0.00** |")
    lines += _by_purpose(entries)
    per_req = grand / requests_in_run if requests_in_run else 0
    calls_per_req = (totals["live_calls"] + totals["cached_calls"]) / requests_in_run if requests_in_run else 0
    lines += ["", f"- Average tokens per request: **{per_req:,.0f}**",
              f"- Average model calls per request (live + cached): **{calls_per_req:.2f}**",
              "- Estimated cost per request: **$0.00** (free tier)."]
    return "\n".join(lines) + "\n"
