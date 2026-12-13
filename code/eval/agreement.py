"""Per-field agreement between two runs of the same cases (e.g. primary vs spillover model)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from config import load_settings
from data_access.loader import load_dataset
from eval.checks import compare_rows, summarize


def _rows(path: Path) -> dict[str, dict[str, Any]]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        out[record["case_id"]] = record["row"]
    return out


def agreement(run_a: str, run_b: str) -> dict[str, Any]:
    settings = load_settings()
    dataset = load_dataset(settings.dataset_dir)
    rows_a = _rows(settings.runs_dir / run_a / "results.jsonl")
    rows_b = _rows(settings.runs_dir / run_b / "results.jsonl")
    shared = sorted(set(rows_a) & set(rows_b))
    scores = [compare_rows(rows_b[c], rows_a[c], dataset.requests[c].budget_usd) for c in shared]
    disagreements = [c for c, s in zip(shared, scores, strict=True) if not s["allocation_exact"]]
    return {"cases": len(shared), "mean_scores": summarize(scores), "allocation_disagreements": disagreements}


if __name__ == "__main__":
    print(json.dumps(agreement(sys.argv[1], sys.argv[2]), indent=1))
