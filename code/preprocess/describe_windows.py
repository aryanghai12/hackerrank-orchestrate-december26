"""P3b: describe each served video window (from video_segment_metrics) with dense, timestamped keyframes.

Whole-file descriptions sample coarsely; placement requirements often hinge on the camera view inside the few
seconds that actually played, so those windows get their own frame-by-frame check.
"""

from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from pathlib import Path

from pydantic import ValidationError

from agent.prompt_loader import load_prompt
from agent.schemas import WindowDescription
from data_access.loader import Dataset
from llm.client import LLMClient
from llm.types import AllModelsUnavailable, LLMRequest, MediaPart, Message, ProviderError
from preprocess.json_output import inline_refs, parse_json_object

log = logging.getLogger(__name__)
FRAMES_PER_WINDOW = 6


def window_key(media_path: str, start_ms: int, end_ms: int) -> str:
    return f"{media_path}#{start_ms}-{end_ms}"


def played_windows(dataset: Dataset) -> list[tuple[str, int, int]]:
    """Distinct (media file, start, end) windows that deliveries actually served."""
    windows: set[tuple[str, int, int]] = set()
    for delivery_id, segments in dataset.segments_by_delivery.items():
        ad = dataset.ads[dataset.deliveries[delivery_id].ad_id]
        start, end = min(s.segment_start_ms for s in segments), max(s.segment_end_ms for s in segments)
        windows.update((path, start, end) for path in ad.media_paths if path.endswith(".mp4"))
    return sorted(windows)


def _frames(path: Path, start_ms: int, end_ms: int) -> list[tuple[int, MediaPart]]:
    step = (end_ms - start_ms) / FRAMES_PER_WINDOW
    stamps = [int(start_ms + step * (i + 0.5)) for i in range(FRAMES_PER_WINDOW)]
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, t_ms in enumerate(stamps):
            out = Path(tmp) / f"w{i}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t_ms / 1000:.3f}", "-i", str(path),
                            "-frames:v", "1", "-vf", "scale=480:-1", str(out)], check=False)
            if out.exists():
                frames.append((t_ms, MediaPart("image/jpeg", out.read_bytes())))
    return frames


def describe_window(client: LLMClient, root: Path, media_path: str, start_ms: int, end_ms: int) -> WindowDescription:
    prompt = load_prompt("describe_window")
    frames = _frames(root / media_path, start_ms, end_ms)
    if not frames:
        raise ValueError(f"no frames extracted for {media_path} {start_ms}-{end_ms}")
    stamps = ", ".join(f"frame {i + 1} at t_ms={t}" for i, (t, _) in enumerate(frames))
    schema = inline_refs(WindowDescription.model_json_schema())
    request = LLMRequest(purpose="vlm", system=prompt.text, prompt_version=prompt.version,
                         messages=[Message(role="user", media=[f for _, f in frames],
                                           text=f"File {media_path}, served window {start_ms}-{end_ms} ms. {stamps}.")],
                         json_schema=schema, max_output_tokens=4000, thinking_level="LOW", case_id=media_path)
    data = parse_json_object(client.generate(request).text)
    data.update({"media_path": media_path, "start_ms": start_ms, "end_ms": end_ms})
    desc = WindowDescription.model_validate(data)
    expected = [t for t, _ in frames]
    if [f.t_ms for f in desc.frames] != expected:
        raise ValueError(f"frame timestamps {[f.t_ms for f in desc.frames]} do not match {expected}")
    return desc


def load_window_descriptions(path: Path) -> dict[str, WindowDescription]:
    if not path.exists():
        return {}
    return {k: WindowDescription.model_validate(v) for k, v in json.loads(path.read_text()).items()}


def describe_windows(client: LLMClient, dataset: Dataset, out_path: Path) -> dict[str, WindowDescription]:
    existing = load_window_descriptions(out_path)
    todo = [w for w in played_windows(dataset) if window_key(*w) not in existing]
    log.info("P3b: %d described, %d to describe", len(existing), len(todo))
    for media_path, start_ms, end_ms in todo:
        try:
            existing[window_key(media_path, start_ms, end_ms)] = describe_window(
                client, dataset.root, media_path, start_ms, end_ms)
        except AllModelsUnavailable as exc:
            log.error("P3b stopped: %s", exc)
            break
        except (ProviderError, ValueError, ValidationError) as exc:
            log.error("P3b failed for %s %d-%d: %s", media_path, start_ms, end_ms, exc)
            continue
        out_path.write_text(json.dumps({k: v.model_dump() for k, v in existing.items()}, indent=1, ensure_ascii=False))
    return existing
