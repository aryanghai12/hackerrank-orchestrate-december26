"""The case manifest: the deterministic briefing the agent receives before choosing tools.

It lists what exists (scopes, ads, limits that carry requirements, comparisons, video reports, named references)
but not the performance numbers; the agent retrieves those with tools. When a placement requirement depends on
what viewers saw, the cached creative descriptions for the affected ads are attached so the agent can decide
exclusions in the same turn it calls plan_allocation.
"""

from __future__ import annotations

from typing import Any

from guardrails.sanitizer import wrap_untrusted
from tools.comparisons import case_comparison_ids
from tools.context import CaseContext
from tools.creative import inspect_creative
from tools.limits import scope_limit_views
from tools.requirements import requirement_items


def _rules_summary(ctx: CaseContext) -> dict[str, Any]:
    data = ctx.rules.model_dump(mode="json", exclude_defaults=True)
    data.pop("dropped_fields", None)
    return data


def _pricing_limits(ctx: CaseContext) -> list[dict[str, Any]]:
    """Effective limit notes that state test prices, fees or slot dates (inputs for price_test)."""
    out = []
    for scope in ctx.scopes:
        for view in scope_limit_views(ctx, scope.scope_id):
            if view.effective is None:
                continue
            label = ctx.labels.get(view.effective.reason, "limit_reason")
            if label.prices_usd:
                ctx.ledger.add(view.effective.limit_id, "manifest")
                out.append({"limit_id": view.effective.limit_id, "scope_id": scope.scope_id, "ad_id": view.ad_id,
                            "prices_usd": label.prices_usd, "dates": label.dates,
                            "note": wrap_untrusted(view.effective.reason, view.effective.limit_id)})
    return out


def build_manifest(ctx: CaseContext) -> dict[str, Any]:
    req, ds = ctx.request, ctx.dataset
    brief = ds.briefs.get(req.campaign_id)
    deliveries = ds.case_deliveries(ctx.case_id)
    ad_ids = sorted({d.ad_id for d in deliveries})
    ctx.ledger.add(ctx.case_id, "manifest")
    ctx.ledger.add(req.campaign_id, "manifest")
    for scope in ctx.scopes:
        ctx.ledger.add(scope.scope_id, "manifest")
    items = requirement_items(ctx)
    for item in items:
        ctx.ledger.add(item.requirement_id, "manifest")
    requirements = [{"requirement_id": i.requirement_id, "scope_id": i.scope_id, "ad_id": i.ad_id, "source": i.source,
                     "requirement": wrap_untrusted(i.requirement, i.requirement_id)} for i in items]
    gated_ads = sorted({i.ad_id for i in items})
    segment_deliveries = [d.delivery_id for d in deliveries if ds.segments_by_delivery.get(d.delivery_id)]
    return {
        "request": {
            "case_id": req.case_id,
            "question": wrap_untrusted(req.question, req.case_id),
            "as_of": req.as_of.isoformat(),
            "decision_deadline": req.decision_deadline.isoformat(),
            "budget_usd": req.budget_usd,
            "objective": req.objective,
            "success_event": req.success_event,
            "outcome_value_usd": req.outcome_value_usd,
            "incentive_cost_usd": req.incentive_cost_usd,
            "secondary_metric": req.secondary_metric,
            "secondary_rule": f"{req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:g}%",
        },
        "brief": wrap_untrusted(brief.text, req.campaign_id) if brief else None,
        "extracted_request_rules": _rules_summary(ctx),
        "scopes": [
            {"scope_id": s.scope_id, "region": s.region, "country": s.country, "audience": s.audience,
             "channel": s.channel, "os": s.os, "language": s.language, "age_band": s.age_band,
             "eligible": bool(s.eligible), "scope_cap_usd": s.cap_label}
            for s in ctx.scopes
        ],
        "ads": [
            {"ad_id": a, "ad_source": ds.ads[a].ad_source, "brand": ds.ads[a].brand, "cta": ds.ads[a].cta,
             "media": list(ds.ads[a].media_paths), "copy": wrap_untrusted(ds.ads[a].ad_copy, a)}
            for a in ad_ids
        ],
        "requirement_checks": requirements,
        "test_pricing_notes": _pricing_limits(ctx),
        "creative_for_requirements": [inspect_creative(ctx, ad_id) for ad_id in gated_ads],
        "comparisons_available": case_comparison_ids(ctx),
        "video_segment_reports_for_deliveries": segment_deliveries,
        "peer_ads_in_campaign": sorted(a.ad_id for a in ds.ads.values()
                                       if a.campaign_id == req.campaign_id and a.ad_source == "peer"),
    }
