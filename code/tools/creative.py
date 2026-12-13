"""Creative inspection from cached media descriptions (P3 pre-pass), ad copy, and played-window engagement."""

from __future__ import annotations

from typing import Any

from agent.schemas import CreativeDescription
from guardrails.sanitizer import injection_flags, wrap_untrusted
from tools.context import CaseContext


def _ms(value: int) -> str:
    seconds, ms = divmod(value, 1000)
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes:02d}:{seconds:02d}.{ms // 100}"


def _describe(desc: CreativeDescription, window: tuple[int, int] | None) -> dict[str, Any]:
    shots = desc.shots
    if window and desc.media_type == "video":
        start, end = window
        shots = [s for s in shots if s.end_ms > start and s.start_ms < end] or shots
    return {
        "media_path": desc.media_path,
        "media_type": desc.media_type,
        "duration_ms": desc.duration_ms,
        "language": desc.language,
        "summary": wrap_untrusted(desc.summary, f"media:{desc.media_path}"),
        "shots": [
            {**s.model_dump(), "on_screen_text": wrap_untrusted(s.on_screen_text, f"media:{desc.media_path}"),
             "span": f"{_ms(s.start_ms)}–{_ms(s.end_ms)}"}
            for s in shots
        ],
        "cta_text_visible": desc.cta_text_visible,
        "offer_or_price_claims": desc.offer_or_price_claims,
        "audio_summary": desc.audio_summary,
        "legibility_issues": desc.legibility_issues,
        "text_addressing_ai_flag": bool(desc.text_addressing_ai) or bool(injection_flags(desc.summary)),
    }


def played_segments(ctx: CaseContext, ad_id: str) -> list[dict[str, Any]]:
    """Video segment engagement for this ad's deliveries in this case (timestamps from the original file)."""
    out = []
    for delivery in ctx.dataset.case_deliveries(ctx.case_id):
        if delivery.ad_id != ad_id:
            continue
        for seg in ctx.dataset.segments_by_delivery.get(delivery.delivery_id, []):
            if seg.reported_on > ctx.request.as_of:
                continue
            ctx.ledger.add(seg.segment_report_id, "inspect_creative")
            out.append({
                "segment_report_id": seg.segment_report_id,
                "delivery_id": delivery.delivery_id,
                "start_ms": seg.segment_start_ms,
                "end_ms": seg.segment_end_ms,
                "span": f"{_ms(seg.segment_start_ms)}–{_ms(seg.segment_end_ms)}",
                "playbacks_at_start": seg.playbacks_at_start,
                "retention_pct": round(100 * seg.playbacks_at_end / seg.playbacks_at_start, 2)
                if seg.playbacks_at_start else None,
                "cta_clicks": seg.cta_clicks,
                "cta_clicks_per_100_playbacks": round(100 * seg.cta_clicks / seg.playbacks_at_start, 2)
                if seg.cta_clicks is not None and seg.playbacks_at_start else None,
            })
    return out


def _served_windows(ctx: CaseContext, paths: tuple[str, ...], window: tuple[int, int] | None) -> list[dict[str, Any]]:
    """Frame-by-frame descriptions of the served windows overlapping `window` (preferred over whole-file shots)."""
    out: list[dict[str, Any]] = []
    if window is None:
        return out
    for desc in ctx.windows.values():
        if desc.media_path not in paths or desc.end_ms <= window[0] or desc.start_ms >= window[1]:
            continue
        out.append({
            "span": f"{_ms(desc.start_ms)}–{_ms(desc.end_ms)}", "start_ms": desc.start_ms, "end_ms": desc.end_ms,
            "window_summary": wrap_untrusted(desc.window_summary, f"media:{desc.media_path}"),
            "frames": [{**f.model_dump(), "at": _ms(f.t_ms),
                        "on_screen_text": wrap_untrusted(f.on_screen_text, f"media:{desc.media_path}")}
                       for f in desc.frames],
        })
    return out


def inspect_creative(ctx: CaseContext, ad_id: str, window_start_ms: int | None = None,
                     window_end_ms: int | None = None) -> dict[str, Any]:
    ad = ctx.dataset.ads.get(ad_id)
    if ad is None:
        return {"error": f"unknown ad_id {ad_id}"}
    ctx.ledger.add(ad_id, "inspect_creative")
    for path in ad.media_paths:
        ctx.ledger.add(f"media:{path}", "inspect_creative")
    segments = played_segments(ctx, ad_id)
    window = None
    if window_start_ms is not None and window_end_ms is not None:
        window = (window_start_ms, window_end_ms)
    elif segments:
        window = (min(s["start_ms"] for s in segments), max(s["end_ms"] for s in segments))
    media = [ctx.media.get(path) for path in ad.media_paths]
    served = _served_windows(ctx, ad.media_paths, window)
    return {
        "ad_id": ad_id,
        "ad_source": ad.ad_source,
        "brand": ad.brand,
        "copy": wrap_untrusted(ad.ad_copy, ad_id),
        "cta_label": ad.cta,
        "played_window_ms": list(window) if window else None,
        "media": [_describe(m, window) for m in media if m is not None],
        "served_window_frames": served,
        "media_missing_description": [p for p, m in zip(ad.media_paths, media, strict=True) if m is None],
        "segments": segments,
    }
