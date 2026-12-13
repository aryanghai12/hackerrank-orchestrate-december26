"""P2: extract request-specific terms from each distinct question (batched), with a grounding check.

Every number, ID and date the model extracts must appear in the question text; anything else is dropped and
recorded in `dropped_fields`, so a hallucinated term can never reach the allocation tool.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from agent.prompt_loader import load_prompt
from agent.schemas import RequestRules
from data_access.loader import Dataset
from llm.client import LLMClient
from llm.types import LLMRequest, Message
from preprocess.batching import run_batches, split_on_parse_error
from preprocess.json_output import parse_json_object
from tools.grounding import date_in_text, ids_in, is_id, numbers_in
from tools.text_labels import text_key

log = logging.getLogger(__name__)
BATCH_SIZE = 6
def _grounded(value: Any, numbers: set[float], ids: set[str], text: str) -> bool:
    if isinstance(value, bool) or value is None:
        return True
    if isinstance(value, int | float):
        return float(value) in numbers
    if isinstance(value, date):
        return date_in_text(value, text)
    if isinstance(value, str) and is_id(value):
        return value in ids
    return True


def ground_rules(rules: RequestRules, question: str) -> RequestRules:
    """Drop any extracted item whose numbers, IDs or dates do not appear in the question."""
    numbers, ids = numbers_in(question), ids_in(question)
    dropped: list[str] = []

    def keep(items: list[Any], name: str) -> list[Any]:
        kept = []
        for item in items:
            values = list(item.model_dump().values()) if hasattr(item, "model_dump") else [item]
            flat = [v for v in values if not isinstance(v, list)]
            nested = [x for v in values if isinstance(v, list) for x in v]
            nested_values = [y for x in nested for y in (x.values() if isinstance(x, dict) else [x])]
            if all(_grounded(v, numbers, ids, question) for v in [*flat, *nested_values]):
                kept.append(item)
            else:
                dropped.append(f"{name}: {item}")
        return kept

    empty = [o for o in rules.fixed_booking_options if not o.lines]
    dropped += [f"fixed_booking_options: no priced lines in {o.name!r}" for o in empty]
    update: dict[str, Any] = {
        "unit_values": keep(rules.unit_values, "unit_values"),
        "fixed_booking_options": keep([o for o in rules.fixed_booking_options if o.lines], "fixed_booking_options"),
        "shared_caps": keep(rules.shared_caps, "shared_caps"),
        "reference_delivery_ids": [d for d in rules.reference_delivery_ids if d in ids],
    }
    for name in ("min_confirmed_outcomes", "offer_credit_per_outcome_usd"):
        value = getattr(rules, name)
        if value is not None and not _grounded(value, numbers, ids, question):
            update[name] = None
            dropped.append(f"{name}: {value}")
    if rules.test_pricing is not None and not all(
        _grounded(v, numbers, ids, question) for v in rules.test_pricing.model_dump().values()
        if v not in (None, 0, 0.0, 2)
    ):
        update["test_pricing"] = None
        dropped.append(f"test_pricing: {rules.test_pricing}")
    update["dropped_fields"] = rules.dropped_fields + dropped
    return rules.model_copy(update=update)


def lenient_rules(raw: dict[str, Any]) -> RequestRules:
    """Validate field by field: an invalid list item or scalar is dropped (and recorded), not the whole rule set."""
    try:
        return RequestRules.model_validate(raw)
    except ValidationError:
        pass
    kept: dict[str, Any] = {}
    dropped: list[str] = []
    for name in RequestRules.model_fields:
        if name not in raw:
            continue
        value = raw[name]
        if isinstance(value, list):
            items = []
            for item in value:
                try:
                    RequestRules.model_validate({name: [item]})
                    items.append(item)
                except ValidationError:
                    dropped.append(f"{name}: invalid item {str(item)[:120]}")
            kept[name] = items
        else:
            try:
                RequestRules.model_validate({name: value})
                kept[name] = value
            except ValidationError:
                dropped.append(f"{name}: invalid value {str(value)[:120]}")
    rules = RequestRules.model_validate(kept)
    return rules.model_copy(update={"dropped_fields": rules.dropped_fields + dropped})


def _rules_from_output(text: str, batch: list[tuple[str, str]]) -> dict[str, RequestRules]:
    raw = parse_json_object(text)
    out = {}
    for key, question in batch:
        if not isinstance(raw.get(key), dict):
            continue
        out[key] = ground_rules(lenient_rules(raw[key]), question)
    return out


def load_rules(path: Path) -> dict[str, RequestRules]:
    if not path.exists():
        return {}
    return {k: RequestRules.model_validate(v) for k, v in json.loads(path.read_text()).items()}


def extract_rules(dataset: Dataset, client: LLMClient, out_path: Path) -> dict[str, RequestRules]:
    prompt = load_prompt("extract_rules")
    existing = load_rules(out_path)
    questions = {text_key(r.question): r.question for r in dataset.requests.values()}
    todo = [(k, q) for k, q in sorted(questions.items()) if k not in existing]
    log.info("P2: %d extracted, %d to extract", len(existing), len(todo))

    def work(batch: list[tuple[str, str]]) -> dict[str, RequestRules]:
        payload = [{"key": k, "question": q} for k, q in batch]
        message = Message(role="user", text="Questions:\n" + json.dumps(payload, ensure_ascii=False))
        request = LLMRequest(purpose="prepass", system=prompt.text, prompt_version=prompt.version,
                             messages=[message], max_output_tokens=8000,
                             thinking_level="MINIMAL")
        return _rules_from_output(client.generate(request).text, batch)

    def save(rules: dict[str, RequestRules]) -> None:
        existing.update(rules)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({k: v.model_dump(mode="json") for k, v in existing.items()}, indent=1,
                                       ensure_ascii=False))

    batches = [todo[i : i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]
    run_batches(batches, split_on_parse_error(work), save, "P2")
    return existing
