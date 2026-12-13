"""Booking-count constraints stated explicitly in the request ("book at most one complete block", "the reservations
are full-budget alternatives; use at most one", "can reserve only one ...")."""

from __future__ import annotations

import re

_SINGLE_BOOKING = re.compile(
    r"book at most one complete block"
    r"|full-budget alternatives"
    r"|(?:can|could) (?:book|buy|reserve) (?:just |only )?one\b[^.]*?\b(?:block|booking|reservation|placement)"
    r"|(?:can )?reserve only one"
    r"|choose one of the [^.]*?\b(?:bookings|blocks|reservations)\b",
    re.IGNORECASE,
)


def single_complete_booking(question: str) -> bool:
    """True when the request allows only one whole booking (no partial blocks, no second placement)."""
    return _SINGLE_BOOKING.search(question) is not None
