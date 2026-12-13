"""Row-level comparisons: a generated plan against a reference plan (gold sample, dev label, or another model)."""

from __future__ import annotations

from typing import Any


def _alloc_map(row: dict[str, Any]) -> dict[tuple[str, str], float]:
    return {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"])
            for a in row.get("allocations_json") or []}


def _metric_map(row: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in row.get("decision_metrics_json") or []}


def _close(a: Any, b: Any, tol: float = 0.01) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def compare_rows(row: dict[str, Any], ref: dict[str, Any], budget: float) -> dict[str, Any]:
    """Field-by-field agreement of `row` with `ref` (all scores in [0, 1] unless noted)."""
    mine, theirs = _alloc_map(row), _alloc_map(ref)
    union = set(mine) | set(theirs)
    abs_error = sum(abs(mine.get(k, 0.0) - theirs.get(k, 0.0)) for k in union)
    mm, tm = _metric_map(row), _metric_map(ref)
    shared = set(mm) & set(tm)
    primary_ok = sum(_close(mm[k]["primary"]["value"], tm[k]["primary"]["value"]) for k in shared)
    limit_ok = sum(mm[k]["secondary"].get("meets_limit") == tm[k]["secondary"].get("meets_limit") for k in shared)
    status_ok = sum(mm[k]["secondary"].get("status") == tm[k]["secondary"].get("status") for k in shared)
    my_cmp, ref_cmp = row.get("comparisons_json") or [], ref.get("comparisons_json") or []
    analyzed = lambda rows: {c.get("comparison_id") for c in rows if c.get("status") == "analyzed"}  # noqa: E731
    proposed = lambda rows: any(c.get("status") == "proposed" for c in rows)  # noqa: E731
    unallocated_diff = abs(float(row["unallocated_budget_usd"]) - float(ref["unallocated_budget_usd"]))
    my_refs = {r["source_id"] for r in row.get("evidence_refs_json") or []}
    ref_refs = {r["source_id"] for r in ref.get("evidence_refs_json") or []}
    return {
        "allocation_exact": mine == theirs,
        "funded_jaccard": len(set(mine) & set(theirs)) / len(union) if union else 1.0,
        "allocation_error_pct_budget": round(100 * abs_error / budget, 2) if budget else 0.0,
        "unallocated_abs_diff": round(unallocated_diff, 2),
        "metric_rows_recall": len(shared) / len(tm) if tm else 1.0,
        "primary_value_agree": primary_ok / len(shared) if shared else 1.0,
        "meets_limit_agree": limit_ok / len(shared) if shared else 1.0,
        "secondary_status_agree": status_ok / len(shared) if shared else 1.0,
        "analyzed_comparisons_match": analyzed(my_cmp) == analyzed(ref_cmp),
        "proposed_test_match": proposed(my_cmp) == proposed(ref_cmp),
        "creative_rec_presence_match": bool(row.get("creative_recommendations_json")) == bool(
            ref.get("creative_recommendations_json")),
        "citation_recall": len(my_refs & ref_refs) / len(ref_refs) if ref_refs else 1.0,
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, float]:
    """Mean of each score across cases (booleans count as 1/0)."""
    if not results:
        return {}
    keys = results[0].keys()
    return {k: round(sum(float(r[k]) for r in results) / len(results), 3) for k in keys}
