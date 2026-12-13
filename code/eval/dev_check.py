"""Development check: score a run's sample rows against the worked sample plans (tuning set only)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

from config import load_settings
from eval.checks import compare_rows, summarize


def load_gold(dataset_dir: Path) -> dict[str, dict[str, Any]]:
    gold = {}
    with (dataset_dir / "sample_output.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            gold[row["case_id"]] = {k: (json.loads(v) if k.endswith("_json") else v) for k, v in row.items()}
    return gold


def main(run_id: str) -> None:
    settings = load_settings()
    gold = load_gold(settings.dataset_dir)
    budgets = {}
    with (settings.dataset_dir / "sample_marketing_requests.csv").open(encoding="utf-8") as fh:
        budgets = {r["case_id"]: float(r["budget_usd"]) for r in csv.DictReader(fh)}
    results = []
    for line in (settings.runs_dir / run_id / "results.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["case_id"] not in gold:
            continue
        scores = compare_rows(record["row"], gold[record["case_id"]], budgets[record["case_id"]])
        scores["turns"] = record["flags"].get("turns", 0)
        scores["llm_fallback"] = record["flags"].get("llm_fallback", False)
        results.append(scores)
        bad = [k for k, v in scores.items()
               if (v is False and k != "llm_fallback") or (isinstance(v, float) and k.endswith("recall") and v < 1)]
        print(f"{record['case_id']:10s} alloc_exact={scores['allocation_exact']!s:5s} turns={scores['turns']} "
              f"issues={bad}")
    print(json.dumps(summarize(results), indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
