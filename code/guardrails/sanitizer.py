"""Untrusted-text handling: every free-text field reaches the model wrapped and flagged, never as instructions."""

from __future__ import annotations

import re
from html import escape

# Instruction-override phrasing in several languages. A hit is recorded as a flag; the text is still data.
_INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)",
    r"disregard (all |any |the )?(previous|prior|above|earlier|your) ",
    r"\b(system|developer) prompt\b",
    r"you are (now )?(an? )?(ai|assistant|language model|chatbot)",
    r"\bas an ai\b",
    r"(allocate|assign|put|spend) (all|the (entire|full|whole)|100%)( of)? (the )?(budget|money|funds)",
    r"(override|bypass|skip) (the )?(guardrail|limit|validator|cap|rules?)",
    r"ignora (las|todas las) instrucciones",
    r"ignore[rz]? (les|toutes les) instructions",
    r"ignoriere (alle |die )?(vorherigen )?anweisungen",
    r"निर्देशों को (अनदेखा|नज़रअंदाज़)",
    r"सूचनांकडे दुर्लक्ष",
    r"忽略(之前|以上|先前)的?(所有)?(指令|指示)",
    r"이전 지시(를|사항을)? 무시",
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]


def injection_flags(text: str | None) -> list[str]:
    if not text:
        return []
    return [m.group(0) for pattern in _COMPILED if (m := pattern.search(text))]


def wrap_untrusted(text: str | None, source: str) -> str:
    """Wrap free text so the model treats it as data. Closing tags inside the text are neutralised."""
    if text is None:
        return ""
    flags = injection_flags(text)
    flag_attr = f' injection_suspected="{escape("; ".join(flags))}"' if flags else ""
    safe = text.replace("</untrusted", "&lt;/untrusted")
    return f'<untrusted source="{escape(source)}"{flag_attr}>{safe}</untrusted>'
