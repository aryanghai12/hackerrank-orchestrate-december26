"""Ad-specific spend limits as known at the cutoff.

A limit row reported after `as_of` did not exist for the decision. Among visible rows, the one with the latest
`effective_on <= as_of` governs; rows effective later are future windows (useful for "what would change").
"""

from __future__ import annotations

from dataclasses import dataclass, field

from data_access.models import AdLimit
from tools.context import CaseContext


@dataclass
class LimitView:
    scope_id: str
    ad_id: str
    effective: AdLimit | None
    superseded: list[AdLimit] = field(default_factory=list)
    future: list[AdLimit] = field(default_factory=list)

    @property
    def cap_usd(self) -> float | None:
        return None if self.effective is None else self.effective.max_spend_usd


def limit_view(ctx: CaseContext, scope_id: str, ad_id: str) -> LimitView:
    as_of = ctx.request.as_of
    visible = [
        lim
        for lim in ctx.dataset.limits_by_scope.get(scope_id, [])
        if lim.ad_id == ad_id and lim.reported_on <= as_of
    ]
    current = [lim for lim in visible if lim.effective_on <= as_of]
    effective = max(current, key=lambda lim: (lim.effective_on, lim.reported_on)) if current else None
    return LimitView(
        scope_id=scope_id,
        ad_id=ad_id,
        effective=effective,
        superseded=[lim for lim in current if lim is not effective],
        future=[lim for lim in visible if lim.effective_on > as_of],
    )


def scope_limit_views(ctx: CaseContext, scope_id: str) -> list[LimitView]:
    ad_ids = sorted({lim.ad_id for lim in ctx.dataset.limits_by_scope.get(scope_id, [])})
    return [limit_view(ctx, scope_id, ad_id) for ad_id in ad_ids]
