"""Grounding checks: numbers, IDs and dates the model supplies must appear in the source text."""

from __future__ import annotations

import re
from datetime import date

_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_ID = re.compile(r"\b(?:ad|delivery)_\d+\b")
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]


def numbers_in(text: str) -> set[float]:
    return {float(m.replace(",", "")) for m in _NUMBER.findall(text)}


def ids_in(text: str) -> set[str]:
    return set(_ID.findall(text))


def is_id(value: str) -> bool:
    return _ID.fullmatch(value) is not None


def date_in_text(value: date, text: str) -> bool:
    lowered = text.lower()
    month = _MONTHS[value.month - 1]
    if value.isoformat() in text:
        return True
    return re.search(rf"\b{month[:3]}[a-z]*\.? {value.day}\b", lowered) is not None
