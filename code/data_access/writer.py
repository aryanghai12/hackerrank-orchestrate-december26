"""output.csv writer: exact header, one validated record per scored case, compact single-line JSON."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

HEADER = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]
JSON_COLUMNS = [c for c in HEADER if c.endswith("_json")]
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}


def _bad_number(value: Any) -> bool:
    return isinstance(value, float) and (math.isnan(value) or math.isinf(value))


def row_problems(row: dict[str, Any]) -> list[str]:
    problems = []
    for column in JSON_COLUMNS:
        value = row.get(column)
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            problems.append(f"{column} must be an array of objects")
    unallocated = row.get("unallocated_budget_usd")
    if not isinstance(unallocated, int | float) or _bad_number(unallocated) or unallocated < 0:
        problems.append("unallocated_budget_usd must be a non-negative number")
    for metric in row.get("decision_metrics_json") or []:
        for side in ("primary", "secondary"):
            status = (metric.get(side) or {}).get("status")
            if status not in STATUSES:
                problems.append(f"decision metric {side} status '{status}' not allowed")
    if not str(row.get("rationale") or "").strip():
        problems.append("rationale is empty")
    return problems


def _cell(column: str, value: Any) -> str:
    if column in JSON_COLUMNS:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if column == "unallocated_budget_usd":
        return str(int(value)) if float(value).is_integer() else f"{value:.2f}"
    return " ".join(str(value).split())


def write_output(rows: list[dict[str, Any]], path: Path, expected_case_ids: list[str]) -> None:
    by_case = {r["case_id"]: r for r in rows}
    missing = [c for c in expected_case_ids if c not in by_case]
    if missing:
        raise ValueError(f"{len(missing)} scored cases have no row, e.g. {missing[:3]}")
    problems = {c: row_problems(by_case[c]) for c in expected_case_ids}
    problems = {c: p for c, p in problems.items() if p}
    if problems:
        raise ValueError(f"invalid rows: {dict(list(problems.items())[:3])}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(HEADER)
        for case_id in expected_case_ids:
            row = by_case[case_id]
            writer.writerow([_cell(column, row[column]) for column in HEADER])
