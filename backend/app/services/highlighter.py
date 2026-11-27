from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import settings
from app.models import SuggestedClip
from app.services.youtube import fetch_fast_transcript


def compute_auto_split_ranges(
    total_duration: float,
    segment_duration: float = 30.0,
    start_time: float = 0.0,
    end_time: float | None = None,
    max_clips: int = 10,
    min_tail_seconds: float = 4.0,
) -> list[tuple[float, float]]:
    if total_duration <= 0:
        return []
    seg_len = max(5.0, float(segment_duration))
    range_start = max(0.0, min(float(start_time), total_duration))
    range_end = total_duration if end_time is None else max(range_start, min(float(end_time), total_duration))
    if range_end - range_start < 1.0:
        return []

    ranges: list[tuple[float, float]] = []
    cursor = range_start
    while cursor < range_end and len(ranges) < max_clips:
        nxt = min(range_end, cursor + seg_len)
        remaining = range_end - nxt
        if 0 < remaining < min_tail_seconds and len(ranges) + 1 <= max_clips:
            # Absorb tiny trailing fragment into this clip
            nxt = range_end
        if nxt - cursor >= 1.0:
            ranges.append((round(cursor, 2), round(nxt, 2)))
        cursor = nxt
        if nxt >= range_end:
            break
    return ranges


def _suggest_with_gemini(
    transcript: list[dict[str, Any]],
    duration: float,
    max_clips: int,
    min_duration: float,
    max_duration: float,
) -> list[SuggestedClip]:
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key.strip())
    compact_lines = [f"[{e['start']:.1f}-{e['end']:.1f}] {e['text']}" for e in transcript[:600]]
    transcript_block = "\n".join(compact_lines)

    prompt = f"""You are a viral short-form video editor (TikTok / Instagram Reels).
Analyze this video transcript (total video duration: {duration:.1f}s) and pick up to {max_clips} engaging, self-contained highlight clips.
Each clip MUST have duration between {min_duration:.0f}s and {max_duration:.0f}s, with start_time >= 0 and end_time <= {duration:.1f}.
Return ONLY a JSON array of objects with keys: "title" (short catchy title), "start_time" (number in seconds), "end_time" (number in seconds), "reason" (brief 1-sentence reason).

Transcript:
{transcript_block}
"""

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
    )
    raw = (response.text or "").strip()
    match = re.search(r"\[.*\]", raw, flags=re.DOTALL)
    if not match:
        return []
    parsed = json.loads(match.group(0))
    results: list[SuggestedClip] = []
    for item in parsed[:max_clips]:
        s = max(0.0, min(duration, float(item.get("start_time", 0))))
        e = max(s + 5.0, min(duration, float(item.get("end_time", s + min_duration))))
        if e - s < 5.0:
            continue
        results.append(
            SuggestedClip(
                title=str(item.get("title") or "AI Highlight")[:100],
                start_time=round(s, 2),
                end_time=round(e, 2),
                reason=str(item.get("reason") or "Engaging highlight selected by Gemini AI")[:220],
                source="gemini",
            )
        )
    return results


def _suggest_heuristic(
    transcript: list[dict[str, Any]],
    duration: float,
    max_clips: int,
    min_duration: float,
    max_duration: float,
) -> list[SuggestedClip]:
    target_len = min(duration, max(min_duration, min(max_duration, (min_duration + max_duration) / 2.0)))
    if duration <= 0:
        return []

    if transcript:
        # Score sliding windows by speech richness + hook punctuation (?, !)
        step = max(5.0, target_len / 2.0)
        candidates: list[tuple[float, float, float, str]] = []
        t = 0.0
        while t + min_duration <= duration:
            win_end = min(duration, t + target_len)
            texts = [e["text"] for e in transcript if e["start"] >= t and e["end"] <= win_end]
            combined = " ".join(texts)
            word_count = len(combined.split())
            hook_bonus = (combined.count("?") * 6) + (combined.count("!") * 4)
            score = word_count + hook_bonus
            snippet = (combined[:72] + "...") if len(combined) > 72 else (combined or f"Segment {int(t)}s")
            candidates.append((score, t, win_end, snippet))
            t += step

        candidates.sort(key=lambda x: x[0], reverse=True)
        chosen: list[SuggestedClip] = []
        for _, s, e, snippet in candidates:
            if any(not (e <= c.start_time or s >= c.end_time) for c in chosen):
                continue
            chosen.append(
                SuggestedClip(
                    title=f"Highlight {len(chosen) + 1}: {snippet[:42]}",
                    start_time=round(s, 2),
                    end_time=round(e, 2),
                    reason="High speech density & conversational hook (local heuristic)",
                    source="heuristic",
                )
            )
            if len(chosen) >= max_clips:
                break
        if chosen:
            chosen.sort(key=lambda c: c.start_time)
            return chosen

    # Fallback when no transcript exists: evenly spaced segments avoiding intro/outro dead air
    usable_start = min(duration * 0.05, 10.0) if duration > target_len * 1.4 else 0.0
    usable_span = max(target_len, duration - usable_start)
    count = min(max_clips, max(1, int(usable_span // target_len)))
    stride = usable_span / max(1, count)
    results: list[SuggestedClip] = []
    for i in range(count):
        s = round(usable_start + i * stride, 2)
        e = round(min(duration, s + target_len), 2)
        if e - s < 3.0:
            continue
        results.append(
            SuggestedClip(
                title=f"Part {i + 1} ({int(s)}s - {int(e)}s)",
                start_time=s,
                end_time=e,
                reason="Evenly distributed highlight window (local fallback)",
                source="heuristic",
            )
        )
    return results


def suggest_highlights(
    youtube_url: str,
    duration: float,
    project_dir: Path,
    *,
    max_clips: int = 4,
    min_duration: float = 25.0,
    max_duration: float = 60.0,
) -> list[SuggestedClip]:
    transcript = fetch_fast_transcript(youtube_url, project_dir) if youtube_url else []
    if settings.gemini_api_key.strip() and transcript:
        try:
            ai_clips = _suggest_with_gemini(transcript, duration, max_clips, min_duration, max_duration)
            if ai_clips:
                return ai_clips
        except Exception:
            pass
    return _suggest_heuristic(transcript, duration, max_clips, min_duration, max_duration)
