"""P1c: signed per-outcome contribution terms from limit notes (only notes that mention a contribution)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from pydantic import ValidationError

from agent.prompt_loader import load_prompt
from agent.schemas import ContributionTerm
from data_access.loader import Dataset
from llm.client import LLMClient
from llm.types import LLMRequest, Message
from preprocess.batching import run_batches, split_on_parse_error
from preprocess.json_output import parse_json_object
from tools.grounding import numbers_in
from tools.text_labels import text_key

log = logging.getLogger(__name__)
BATCH_SIZE = 16
_MENTIONS_CONTRIBUTION = re.compile(r"contribution", re.IGNORECASE)  # cost filter: other notes carry no terms


def _grounded(term: ContributionTerm, note: str) -> ContributionTerm:
    numbers = numbers_in(note)
    update = {k: None for k in ("contribution_per_outcome_usd", "booking_price_usd")
              if getattr(term, k) is not None and float(getattr(term, k)) not in numbers}
    return term.model_copy(update=update)


def _terms_from_output(text: str, batch: list[tuple[str, str]]) -> dict[str, ContributionTerm]:
    raw = parse_json_object(text)
    out = {}
    for key, note in batch:
        try:
            out[key] = _grounded(ContributionTerm.model_validate(raw[key]), note)
        except (KeyError, ValidationError) as exc:
            log.warning("no valid contribution term for %s: %s", key, exc)
    return out


def load_contribution_terms(path: Path) -> dict[str, ContributionTerm]:
    if not path.exists():
        return {}
    return {k: ContributionTerm.model_validate(v) for k, v in json.loads(path.read_text()).items()}


def extract_contribution_terms(dataset: Dataset, client: LLMClient, out_path: Path) -> dict[str, ContributionTerm]:
    prompt = load_prompt("extract_contribution")
    existing = load_contribution_terms(out_path)
    notes = {text_key(lim.reason): lim.reason for lim in dataset.limits.values()
             if _MENTIONS_CONTRIBUTION.search(lim.reason)}
    todo = [(k, n) for k, n in sorted(notes.items()) if k not in existing]
    log.info("P1c: %d extracted, %d to extract", len(existing), len(todo))

    def work(batch: list[tuple[str, str]]) -> dict[str, ContributionTerm]:
        payload = [{"key": k, "note": n} for k, n in batch]
        message = Message(role="user", text="Notes:\n" + json.dumps(payload, ensure_ascii=False))
        request = LLMRequest(purpose="prepass", system=prompt.text, prompt_version=prompt.version,
                             messages=[message], max_output_tokens=4000, thinking_level="MINIMAL")
        return _terms_from_output(client.generate(request).text, batch)

    def save(terms: dict[str, ContributionTerm]) -> None:
        existing.update(terms)
        out_path.write_text(json.dumps({k: v.model_dump() for k, v in existing.items()}, indent=1))

    run_batches([todo[i : i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)], split_on_parse_error(work),
                save, "P1c")
    return existing
