"""Read-only loading of the supplied dataset into typed, indexed rows."""

from __future__ import annotations

import csv
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from data_access.models import (
    AbArm,
    Ad,
    AdLimit,
    Brief,
    Delivery,
    OutcomeReport,
    Request,
    Scope,
    SecondaryReport,
    VideoSegment,
)

_CAMPAIGN_ID = re.compile(r"\*\*Campaign ID\*\*\s*`(campaign_\d+)`")


def _rows(db_path: Path, sql: str) -> list[dict[str, Any]]:
    uri = f"file:{db_path}?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql)]


def _read_requests(path: Path, is_sample: bool) -> list[Request]:
    with path.open(encoding="utf-8", newline="") as fh:
        return [Request.model_validate({**row, "is_sample": is_sample}) for row in csv.DictReader(fh)]


def _read_briefs(folder: Path) -> dict[str, Brief]:
    briefs: dict[str, Brief] = {}
    for md in sorted(folder.glob("*.md")):
        text = md.read_text(encoding="utf-8")
        match = _CAMPAIGN_ID.search(text)
        if match:
            briefs[match.group(1)] = Brief(campaign_id=match.group(1), slug=md.stem, text=text)
    return briefs


def _to_ad(row: dict[str, Any]) -> Ad:
    paths = tuple(p.strip() for p in (row.get("media_path") or "").splitlines() if p.strip())
    fields = {k: v for k, v in row.items() if k != "media_path"}
    return Ad(**fields, media_paths=paths)


def _group(items: list[Any], attr: str) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = defaultdict(list)
    for item in items:
        grouped[getattr(item, attr)].append(item)
    return dict(grouped)


@dataclass
class Dataset:
    """All supplied inputs, indexed by the keys the tools join on."""

    root: Path
    requests: dict[str, Request]
    scored_case_ids: list[str]
    sample_case_ids: list[str]
    briefs: dict[str, Brief]
    ads: dict[str, Ad]
    scopes: dict[str, Scope]
    deliveries: dict[str, Delivery]
    limits: dict[str, AdLimit]
    scopes_by_case: dict[str, list[Scope]] = field(default_factory=dict)
    deliveries_by_scope: dict[str, list[Delivery]] = field(default_factory=dict)
    outcomes_by_delivery: dict[str, list[OutcomeReport]] = field(default_factory=dict)
    secondary_by_delivery: dict[str, list[SecondaryReport]] = field(default_factory=dict)
    limits_by_scope: dict[str, list[AdLimit]] = field(default_factory=dict)
    arms_by_comparison: dict[str, list[AbArm]] = field(default_factory=dict)
    arms_by_delivery: dict[str, list[AbArm]] = field(default_factory=dict)
    segments_by_delivery: dict[str, list[VideoSegment]] = field(default_factory=dict)
    report_ids: set[str] = field(default_factory=set)

    def case_deliveries(self, case_id: str) -> list[Delivery]:
        return [d for s in self.scopes_by_case.get(case_id, []) for d in self.deliveries_by_scope.get(s.scope_id, [])]

    def known_source_ids(self) -> set[str]:
        """Every ID the plan may cite."""
        return (
            set(self.requests)
            | set(self.briefs)
            | {f"media:{p}" for ad in self.ads.values() for p in ad.media_paths}
            | set(self.ads)
            | set(self.scopes)
            | set(self.deliveries)
            | set(self.limits)
            | set(self.arms_by_comparison)
            | self.report_ids
        )


def load_dataset(root: Path) -> Dataset:
    scored = _read_requests(root / "marketing_requests.csv", is_sample=False)
    samples = _read_requests(root / "sample_marketing_requests.csv", is_sample=True)
    ads = {r["ad_id"]: _to_ad(r) for r in _rows(root / "ads.sqlite", "select * from ads")}
    scopes = {r["scope_id"]: Scope(**r) for r in _rows(root / "case_scopes.sqlite", "select * from case_scopes")}
    deliveries = {
        r["delivery_id"]: Delivery(**r) for r in _rows(root / "delivery_report.sqlite", "select * from delivery_report")
    }
    outcomes = [OutcomeReport(**r) for r in _rows(root / "outcome_reports.sqlite", "select * from outcome_reports")]
    secondary = [
        SecondaryReport(**r) for r in _rows(root / "secondary_reports.sqlite", "select * from secondary_reports")
    ]
    limits = [AdLimit(**r) for r in _rows(root / "ad_limits.sqlite", "select * from ad_limits")]
    arms = [AbArm(**r) for r in _rows(root / "ab_tests.sqlite", "select * from ab_tests")]
    segments = [
        VideoSegment(**r)
        for r in _rows(root / "video_segment_metrics.sqlite", "select * from video_segment_metrics")
    ]
    return Dataset(
        root=root,
        requests={r.case_id: r for r in [*scored, *samples]},
        scored_case_ids=[r.case_id for r in scored],
        sample_case_ids=[r.case_id for r in samples],
        briefs=_read_briefs(root / "campaign_briefs"),
        ads=ads,
        scopes=scopes,
        deliveries=deliveries,
        limits={lim.limit_id: lim for lim in limits},
        scopes_by_case=_group([s for s in scopes.values() if s.case_id], "case_id"),
        deliveries_by_scope=_group(list(deliveries.values()), "scope_id"),
        outcomes_by_delivery=_group(outcomes, "delivery_id"),
        secondary_by_delivery=_group(secondary, "delivery_id"),
        limits_by_scope=_group(limits, "scope_id"),
        arms_by_comparison=_group(arms, "comparison_id"),
        arms_by_delivery=_group(arms, "delivery_id"),
        segments_by_delivery=_group(segments, "delivery_id"),
        report_ids={o.report_id for o in outcomes}
        | {s.report_id for s in secondary}
        | {v.segment_report_id for v in segments},
    )
