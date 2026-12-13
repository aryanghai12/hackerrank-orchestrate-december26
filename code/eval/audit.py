"""Offline audit (no API calls): which finished cases would change under the current deterministic code?

Replays each case's final allocation with the agent's own exclusions and minimum-outcome setting; any difference
means a code fix affects that case and it should be redone (`main.py run --redo ...`).

  python -m eval.audit --run-id final
"""

from __future__ import annotations

import argparse

from agent.schemas import Exclusion
from config import load_settings
from data_access.loader import load_dataset
from eval.run_eval import _traces
from main import _inputs
from tools.allocation import plan_allocation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="final")
    args = parser.parse_args()
    settings = load_settings()
    dataset = load_dataset(settings.dataset_dir)
    inputs = _inputs(settings, dataset)
    changed = []
    traces = _traces(settings.runs_dir / args.run_id)
    for case_id, trace in traces.items():
        final = trace["allocations_computed"][trace["final_allocation_id"]]
        exclusions = [Exclusion(**e) for e in final["params"].get("exclusions", [])]
        result = plan_allocation(inputs.context(case_id), exclusions=exclusions,
                                 min_outcomes=final["params"].get("min_outcomes"))
        now = sorted((a.ad_id, a.scope_id, a.amount_usd) for a in result.allocations)
        before = sorted((a["ad_id"], a["scope_id"], a["amount_usd"]) for a in final["allocations"])
        if now != before:
            changed.append(case_id)
            print(f"{case_id}: run {before} -> now {now}")
    print(f"audited {len(traces)} cases; {len(changed)} change")
    print("REDO:", ",".join(sorted(changed, key=lambda c: int(c.split("_")[1]))))


if __name__ == "__main__":
    main()
