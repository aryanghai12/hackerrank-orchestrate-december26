"""P1: label every distinct provenance text once (batched), saved to artifacts/text_labels.json."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import ValidationError

from agent.prompt_loader import load_prompt
from agent.schemas import TextLabel, TextType
from data_access.loader import Dataset
from llm.client import LLMClient
from llm.types import LLMRequest, Message
from preprocess.batching import run_batches, split_on_parse_error
from preprocess.json_output import parse_json_object
from tools.text_labels import text_key

log = logging.getLogger(__name__)
BATCH_SIZE = 25


def distinct_texts(dataset: Dataset) -> dict[str, tuple[TextType, str]]:
    texts: dict[str, tuple[TextType, str]] = {}
    for rows in dataset.outcomes_by_delivery.values():
        for row in rows:
            if row.measurement_definition:
                texts[text_key(row.measurement_definition)] = ("measurement_definition", row.measurement_definition)
    for lim in dataset.limits.values():
        texts[text_key(lim.reason)] = ("limit_reason", lim.reason)
    for arms in dataset.arms_by_comparison.values():
        for arm in arms:
            texts[text_key(arm.changed_element)] = ("ab_change", arm.changed_element)
    return texts


def _labels_from_output(text: str, batch: list[tuple[str, TextType, str]]) -> dict[str, TextLabel]:
    raw = parse_json_object(text)
    out = {}
    for key, text_type, _ in batch:
        if key not in raw or not isinstance(raw[key], dict):
            continue
        try:
            label = TextLabel.model_validate({**raw[key], "text_type": text_type, "source": "llm"})
        except ValidationError as exc:
            log.warning("invalid label for %s: %s", key, exc)
            continue
        if label.kind == "single_element":
            label = label.model_copy(update={"single_element": True})
        out[key] = label
    return out


def classify_texts(dataset: Dataset, client: LLMClient, out_path: Path) -> dict[str, TextLabel]:
    prompt = load_prompt("classify_texts")
    existing = {k: TextLabel.model_validate(v) for k, v in json.loads(out_path.read_text()).items()} \
        if out_path.exists() else {}
    todo = [(k, t, s) for k, (t, s) in sorted(distinct_texts(dataset).items()) if k not in existing]
    log.info("P1: %d labelled, %d to label", len(existing), len(todo))

    def work(batch: list[tuple[str, TextType, str]]) -> dict[str, TextLabel]:
        payload = [{"key": k, "text_type": t, "text": s} for k, t, s in batch]
        message = Message(role="user", text="Inputs:\n" + json.dumps(payload, ensure_ascii=False))
        request = LLMRequest(purpose="prepass", system=prompt.text, prompt_version=prompt.version,
                             messages=[message], max_output_tokens=8000,
                             thinking_level="MINIMAL")
        return _labels_from_output(client.generate(request).text, batch)

    def save(labels: dict[str, TextLabel]) -> None:
        existing.update(labels)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({k: v.model_dump() for k, v in existing.items()}, indent=1, ensure_ascii=False))

    batches = [todo[i : i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]
    run_batches(batches, split_on_parse_error(work), save, "P1")
    return existing
