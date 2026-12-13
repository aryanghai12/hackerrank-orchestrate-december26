"""Comparability checks for reference extracts, past reports and peer ads."""

from __future__ import annotations

from typing import Any

from data_access.models import Delivery
from tools.context import CaseContext
from tools.performance import select_outcome


def _delivery_check(ctx: CaseContext, delivery: Delivery) -> dict[str, Any]:
    req = ctx.request
    scope = ctx.dataset.scopes[delivery.scope_id]
    ad = ctx.dataset.ads.get(delivery.ad_id)
    rows = [r for r in ctx.dataset.outcomes_by_delivery.get(delivery.delivery_id, []) if r.reported_on <= req.as_of]
    events = sorted({r.event for r in rows})
    outcome = select_outcome(ctx, delivery)
    reasons = []
    if scope.case_id != req.case_id:
        reasons.append("scope belongs to a different request or is a peer scope")
    elif not scope.eligible:
        reasons.append("scope is not eligible for this request")
    if ad is not None and ad.ad_source == "peer":
        reasons.append(f"peer brand ({ad.brand}); different offer, audience and measurement")
    if req.success_event not in events:
        reasons.append(f"does not measure {req.success_event}; reports only {', '.join(events) or 'nothing'}")
    elif outcome.status != "confirmed":
        reasons.append(f"qualifying count is {outcome.status} at the cutoff")
    ctx.ledger.add(delivery.delivery_id, "check_reference")
    ctx.ledger.add_many([r.report_id for r in rows], "check_reference")
    return {
        "delivery_id": delivery.delivery_id,
        "ad_id": delivery.ad_id,
        "scope_id": delivery.scope_id,
        "region": scope.region,
        "audience": scope.audience,
        "os": scope.os,
        "delivery_date": delivery.delivery_date.isoformat(),
        "spend_usd": delivery.spend_usd,
        "clicks": delivery.clicks,
        "events_reported": {r.event: r.count for r in rows},
        "qualifying_outcomes": outcome.count,
        "usable_as_benchmark": not reasons,
        "reasons": reasons,
    }


def check_reference(ctx: CaseContext, delivery_id: str | None = None, ad_id: str | None = None) -> dict[str, Any]:
    if delivery_id:
        delivery = ctx.dataset.deliveries.get(delivery_id)
        if delivery is None:
            return {"error": f"unknown delivery_id {delivery_id}"}
        return _delivery_check(ctx, delivery)
    ad = ctx.dataset.ads.get(ad_id or "")
    if ad is None:
        return {"error": f"unknown ad_id {ad_id}"}
    ctx.ledger.add(ad.ad_id, "check_reference")
    deliveries = [d for d in ctx.dataset.deliveries.values() if d.ad_id == ad.ad_id]
    return {"ad_id": ad.ad_id, "brand": ad.brand, "ad_source": ad.ad_source,
            "deliveries": [_delivery_check(ctx, d) for d in deliveries]}
