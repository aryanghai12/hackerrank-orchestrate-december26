"""Placement requirements that need an explicit per-ad decision (from signed limit notes or the request text)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tools.context import CaseContext
from tools.limits import scope_limit_views


@dataclass(frozen=True)
class RequirementItem:
    requirement_id: str  # the limit ID, or the case_id when the question states the requirement
    scope_id: str
    ad_id: str
    requirement: str
    source: str  # "limit" or "request"


# A question-stated element counts as a placement requirement only if its own sentence states a requirement
# (guards against extracted context such as held-fixed lists or campaign descriptions).
_REQUIREMENT_VERB = re.compile(r"\b(requires?|required|must (?:use|show|keep|include|retain|display)|"
                               r"needs? (?:the|a|an)|approval requires)\b", re.IGNORECASE)


def stated_requirements(question: str, elements: list[str]) -> list[str]:
    sentences = re.split(r"(?<=[.?!])\s+", question)
    return [e for e in elements if any(e.lower() in s.lower() and _REQUIREMENT_VERB.search(s) for s in sentences)]


def requirement_items(ctx: CaseContext) -> list[RequirementItem]:
    items: list[RequirementItem] = []
    for scope in ctx.scopes:
        if not scope.eligible or scope.room_usd <= 0:
            continue
        for view in scope_limit_views(ctx, scope.scope_id):
            if view.effective is None:
                continue
            label = ctx.labels.get(view.effective.reason, "limit_reason")
            if label.kind == "creative_requirement" or label.requirement_text:
                items.append(RequirementItem(view.effective.limit_id, scope.scope_id, view.ad_id,
                                             label.requirement_text or view.effective.reason, "limit"))
        stated = stated_requirements(ctx.request.question, ctx.rules.required_creative_elements)
        if stated:
            ads = sorted({d.ad_id for d in ctx.dataset.deliveries_by_scope.get(scope.scope_id, [])
                          if ctx.dataset.ads[d.ad_id].ad_source == "campaign"})
            text = "; ".join(stated)
            items += [RequirementItem(ctx.case_id, scope.scope_id, ad, text, "request") for ad in ads]
    return items
