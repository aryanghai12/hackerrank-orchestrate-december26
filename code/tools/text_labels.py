"""Labels for the free-text provenance fields (P1 pre-pass output), with a flagged heuristic fallback.

The LLM pre-pass (preprocess/classify_texts.py) labels every distinct measurement definition, limit reason
and A/B change description once. If a label is missing (e.g. the pre-pass could not run), a conservative
keyword heuristic is used instead and the label is marked source="heuristic" so traces and the eval can count it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from agent.schemas import TextLabel, TextType

_HEURISTIC_OUTCOME = (
    ("dashboard placeholder", "placeholder"),
    ("operational dashboard", "operational_dashboard"),
    ("planning deck", "planning_attribution"),
    ("paid outbound clicks", "outbound_clicks"),
    ("review still open", "pending_review"),
    ("final unique qualifying", "final_reconciled"),
    ("replacing the cumulative", "signed_replacing"),
    ("signed seven-day reconciliation", "signed_reconciliation"),
    ("randomized placement pilot", "pilot_final"),
    ("denominator", "funnel_denominator"),
)
_HEURISTIC_LIMIT = (
    ("superseded", "superseded"),
    ("next allocation window", "future_window"),
    ("next booking proposal", "future_window"),
    ("next release", "future_window"),
    ("after the next inventory check", "future_window"),
    ("provisional", "provisional"),
    ("requires", "creative_requirement"),
    ("needs the", "creative_requirement"),
    ("names the other market", "creative_requirement"),
    ("signed", "signed_clearance"),
)


def text_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


def heuristic_label(text: str, text_type: TextType) -> TextLabel:
    lowered = text.lower()
    if text_type == "measurement_definition":
        kind = next((k for pat, k in _HEURISTIC_OUTCOME if pat in lowered), "outcome_definition")
        qualifies = kind not in {
            "placeholder",
            "operational_dashboard",
            "planning_attribution",
            "outbound_clicks",
            "pending_review",
            "funnel_denominator",
        }
        return TextLabel(text_type=text_type, kind=kind, qualifies_as_outcome=qualifies, source="heuristic")
    if text_type == "limit_reason":
        kind = next((k for pat, k in _HEURISTIC_LIMIT if pat in lowered), "other")
        requirement = text if kind == "creative_requirement" else None
        return TextLabel(text_type=text_type, kind=kind, requirement_text=requirement, source="heuristic")
    return TextLabel(text_type=text_type, kind="unknown", single_element=None, source="heuristic")


class TextLabelStore:
    """Lookup of P1 labels by text hash; falls back to the heuristic."""

    def __init__(self, labels: dict[str, TextLabel]):
        self._labels = labels

    @classmethod
    def load(cls, path: Path) -> TextLabelStore:
        if not path.exists():
            return cls({})
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls({k: TextLabel.model_validate(v) for k, v in raw.items()})

    def get(self, text: str, text_type: TextType) -> TextLabel:
        label = self._labels.get(text_key(text))
        if label is not None and label.text_type == text_type:
            return label
        return heuristic_label(text, text_type)

    def __len__(self) -> int:
        return len(self._labels)
