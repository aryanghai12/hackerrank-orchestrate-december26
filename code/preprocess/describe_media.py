"""P3: one schema-validated description per media file (video sent inline; ffmpeg keyframes as fallback)."""

from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from pathlib import Path

from pydantic import ValidationError

from agent.prompt_loader import load_prompt
from agent.schemas import CreativeDescription
from llm.client import LLMClient
from llm.types import AllModelsUnavailable, LLMRequest, MediaPart, Message, ProviderError
from preprocess.json_output import inline_refs, parse_json_object

log = logging.getLogger(__name__)
_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4"}
KEYFRAME_STEP_S = 2.0
MAX_KEYFRAMES = 16


def video_duration_ms(path: Path) -> int | None:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=False)
    try:
        return int(float(out.stdout.strip()) * 1000)
    except ValueError:
        return None


def keyframes(path: Path, duration_ms: int) -> list[tuple[int, MediaPart]]:
    """Fallback: low-resolution frames every KEYFRAME_STEP_S seconds, each tagged with its timestamp."""
    frames: list[tuple[int, MediaPart]] = []
    step = max(KEYFRAME_STEP_S, duration_ms / 1000 / MAX_KEYFRAMES)
    with tempfile.TemporaryDirectory() as tmp:
        t = 0.0
        while t * 1000 < duration_ms and len(frames) < MAX_KEYFRAMES:
            out = Path(tmp) / f"f{len(frames)}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=360:-1", str(out)], check=False)
            if out.exists():
                frames.append((int(t * 1000), MediaPart("image/jpeg", out.read_bytes())))
            t += step
    return frames


def _validated(raw_text: str, rel_path: str, media_type: str, duration_ms: int | None) -> CreativeDescription:
    data = parse_json_object(raw_text)
    data.update({"media_path": rel_path, "media_type": media_type, "duration_ms": duration_ms})
    desc = CreativeDescription.model_validate(data)
    shots = sorted(desc.shots, key=lambda s: s.start_ms)
    if media_type == "video" and duration_ms:
        for shot in shots:
            shot.end_ms = min(max(shot.end_ms, shot.start_ms), duration_ms)
        if not shots or shots[0].start_ms > 1000:
            raise ValueError("video shots do not start at the beginning of the file")
    return desc.model_copy(update={"shots": shots})


def describe_one(client: LLMClient, root: Path, rel_path: str) -> CreativeDescription:
    prompt = load_prompt("describe_media")
    path = root / rel_path
    mime = _MIME.get(path.suffix.lower(), "application/octet-stream")
    media_type = "video" if mime.startswith("video/") else "image"
    duration = video_duration_ms(path) if media_type == "video" else None
    schema = inline_refs(CreativeDescription.model_json_schema())
    note = f"File: {rel_path}. Media type: {media_type}." + (f" Duration: {duration} ms." if duration else "")
    media = [MediaPart(mime, path.read_bytes())]
    try:
        result = client.generate(LLMRequest(purpose="vlm", system=prompt.text, prompt_version=prompt.version,
                                            messages=[Message(role="user", text=note, media=media)],
                                            json_schema=schema, max_output_tokens=8000, thinking_level="LOW",
                                            case_id=rel_path))
        return _validated(result.text, rel_path, media_type, duration)
    except (ProviderError, ValueError, ValidationError) as exc:
        if media_type != "video" or duration is None:
            raise
        log.warning("inline video failed for %s (%s); using keyframes", rel_path, exc)
    frames = keyframes(path, duration)
    stamps = ", ".join(f"frame {i + 1} at {ms} ms" for i, (ms, _) in enumerate(frames))
    result = client.generate(LLMRequest(
        purpose="vlm", system=prompt.text, prompt_version=prompt.version,
        messages=[Message(role="user", text=f"{note} Keyframes (in order): {stamps}.",
                          media=[f for _, f in frames])],
        json_schema=schema, max_output_tokens=8000, thinking_level="LOW", case_id=rel_path))
    return _validated(result.text, rel_path, media_type, duration)


def load_media_descriptions(path: Path) -> dict[str, CreativeDescription]:
    if not path.exists():
        return {}
    return {k: CreativeDescription.model_validate(v) for k, v in json.loads(path.read_text()).items()}


def describe_media(client: LLMClient, dataset_root: Path, out_path: Path, media_paths: list[str]) -> dict[
        str, CreativeDescription]:
    existing = load_media_descriptions(out_path)
    todo = [p for p in sorted(set(media_paths)) if p not in existing]
    log.info("P3: %d described, %d to describe", len(existing), len(todo))
    for rel_path in todo:
        try:
            existing[rel_path] = describe_one(client, dataset_root, rel_path)
        except AllModelsUnavailable as exc:
            log.error("P3 stopped: %s", exc)
            break
        except (ProviderError, ValueError, ValidationError) as exc:
            log.error("P3 failed for %s: %s", rel_path, exc)
            continue
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({k: v.model_dump() for k, v in existing.items()}, indent=1, ensure_ascii=False))
    return existing
