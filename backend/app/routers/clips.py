from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.auth import require_auth
from app.config import settings
from app.db import delete_clip_row, get_clip_row, get_project_row, update_clip_row
from app.models import ClipOut, ClipUpdateRequest, SpeakerFocus, TranscribeClipRequest, WordItem
from app.routers.projects import enqueue_clip_render, enqueue_clip_transcription, serialize_clip
from app.services.framer import get_or_compute_framing_track
from app.services.renderer import ensure_clip_preview_mp4
from app.services.transcriber import group_words_to_segments


router = APIRouter(prefix="/api/clips", tags=["clips"], dependencies=[Depends(require_auth)])


@router.get("/{clip_id}", response_model=ClipOut)
async def get_clip(clip_id: str) -> ClipOut:
    row = await get_clip_row(clip_id)
    if not row:
        raise HTTPException(status_code=404, detail="Clip not found")
    return serialize_clip(row)


@router.patch("/{clip_id}", response_model=ClipOut)
async def update_clip(clip_id: str, payload: ClipUpdateRequest) -> ClipOut:
    existing = await get_clip_row(clip_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Clip not found")

    updates: dict[str, Any] = {}
    if payload.title is not None:
        updates["title"] = payload.title.strip() or existing["title"]

    new_start = float(existing["start_time"]) if payload.start_time is None else float(payload.start_time)
    new_end = float(existing["end_time"]) if payload.end_time is None else float(payload.end_time)
    if new_end - new_start < 1.0:
        raise HTTPException(status_code=400, detail="Clip duration must be at least 1 second")
    if payload.start_time is not None:
        updates["start_time"] = round(new_start, 2)
    if payload.end_time is not None:
        updates["end_time"] = round(new_end, 2)

    if payload.framing_mode is not None:
        updates["framing_mode"] = payload.framing_mode

    current_style = json.loads(existing["style_json"]) if isinstance(existing["style_json"], str) else existing["style_json"]
    words_per_line = int(current_style.get("words_per_line", 3))
    style_changed_wpl = False

    if payload.style is not None:
        style_dict = payload.style.model_dump()
        updates["style_json"] = style_dict
        if int(style_dict.get("words_per_line", 3)) != words_per_line:
            words_per_line = int(style_dict["words_per_line"])
            style_changed_wpl = True

    if payload.words is not None:
        updates["words_json"] = [w.model_dump() for w in payload.words]
        recomputed = group_words_to_segments(payload.words, words_per_line=words_per_line)
        updates["segments_json"] = [s.model_dump() for s in recomputed]
    elif payload.segments is not None:
        flattened: list[WordItem] = []
        for seg in payload.segments:
            if seg.words:
                flattened.extend(seg.words)
            else:
                tokens = [tok for tok in seg.text.split() if tok.strip()]
                step = max(0.08, (seg.end - seg.start) / max(1, len(tokens)))
                for i, tok in enumerate(tokens):
                    ws = seg.start + i * step
                    flattened.append(WordItem(word=tok, start=round(ws, 3), end=round(ws + step, 3)))
        updates["words_json"] = [w.model_dump() for w in flattened]
        updates["segments_json"] = [s.model_dump() for s in group_words_to_segments(flattened, words_per_line=words_per_line)]
    elif style_changed_wpl:
        raw_words = json.loads(existing["words_json"]) if isinstance(existing["words_json"], str) else existing["words_json"]
        parsed_words = [WordItem.model_validate(w) for w in raw_words]
        updates["segments_json"] = [s.model_dump() for s in group_words_to_segments(parsed_words, words_per_line=words_per_line)]

    await update_clip_row(clip_id, updates)
    updated = await get_clip_row(clip_id)
    assert updated is not None
    return serialize_clip(updated)


@router.delete("/{clip_id}")
async def delete_clip(clip_id: str) -> dict[str, bool]:
    existing = await get_clip_row(clip_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Clip not found")
    await delete_clip_row(clip_id)
    clip_dir = settings.projects_path / existing["project_id"] / "clips" / clip_id
    shutil.rmtree(clip_dir, ignore_errors=True)
    return {"deleted": True}


@router.post("/{clip_id}/transcribe")
async def transcribe_clip_endpoint(
    clip_id: str,
    payload: TranscribeClipRequest | None = None,
) -> dict[str, Any]:
    clip_row = await get_clip_row(clip_id)
    if not clip_row:
        raise HTTPException(status_code=404, detail="Clip not found")
    project_row = await get_project_row(clip_row["project_id"])
    if not project_row or project_row["status"] != "ready":
        raise HTTPException(status_code=400, detail="Project source video is not ready")

    job = await enqueue_clip_transcription(
        project_row,
        clip_row,
        language=payload.language if payload else None,
        whisper_model=payload.whisper_model if payload else None,
    )
    return {"job": job}


@router.post("/{clip_id}/render")
async def render_clip_endpoint(clip_id: str) -> dict[str, Any]:
    clip_row = await get_clip_row(clip_id)
    if not clip_row:
        raise HTTPException(status_code=404, detail="Clip not found")
    project_row = await get_project_row(clip_row["project_id"])
    if not project_row or project_row["status"] != "ready":
        raise HTTPException(status_code=400, detail="Project source video is not ready")

    job = await enqueue_clip_render(project_row, clip_row)
    return {"job": job}


@router.get("/{clip_id}/framing-track")
async def get_clip_framing_track(
    clip_id: str,
    focus: SpeakerFocus | None = Query(default=None),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    clip_row = await get_clip_row(clip_id)
    if not clip_row:
        raise HTTPException(status_code=404, detail="Clip not found")
    project_row = await get_project_row(clip_row["project_id"])
    if not project_row or not project_row.get("video_path"):
        raise HTTPException(status_code=404, detail="Project video not ready")

    source_video = Path(project_row["video_path"])
    if not source_video.exists():
        raise HTTPException(status_code=404, detail="Source video missing")

    style_data = (
        json.loads(clip_row["style_json"])
        if isinstance(clip_row["style_json"], str)
        else clip_row["style_json"]
    )
    chosen_focus: SpeakerFocus = focus or style_data.get("speaker_focus") or "auto"
    clip_dir = settings.projects_path / clip_row["project_id"] / "clips" / clip_id

    return await asyncio.to_thread(
        get_or_compute_framing_track,
        source_video,
        clip_dir,
        start_time=float(clip_row["start_time"]),
        end_time=float(clip_row["end_time"]),
        speaker_focus=chosen_focus,
        force_refresh=refresh,
    )


@router.get("/{clip_id}/preview")
async def get_clip_preview(clip_id: str) -> FileResponse:
    clip_row = await get_clip_row(clip_id)
    if not clip_row:
        raise HTTPException(status_code=404, detail="Clip not found")
    project_row = await get_project_row(clip_row["project_id"])
    if not project_row or not project_row.get("video_path"):
        raise HTTPException(status_code=404, detail="Project video not ready")

    source_video = Path(project_row["video_path"])
    if not source_video.exists():
        raise HTTPException(status_code=404, detail="Source video missing")

    clip_dir = settings.projects_path / clip_row["project_id"] / "clips" / clip_id
    preview_path = await asyncio.to_thread(
        ensure_clip_preview_mp4,
        source_video,
        clip_dir,
        float(clip_row["start_time"]),
        float(clip_row["end_time"]),
    )
    return FileResponse(preview_path, media_type="video/mp4")


@router.get("/{clip_id}/output")
async def download_clip_output(
    clip_id: str,
    download: bool = Query(default=False),
) -> FileResponse:
    clip_row = await get_clip_row(clip_id)
    if not clip_row or not clip_row.get("output_path"):
        raise HTTPException(status_code=404, detail="Rendered video not found")
    out_path = Path(clip_row["output_path"])
    if not out_path.exists():
        raise HTTPException(status_code=404, detail="Rendered file missing on disk")

    safe_name = re.sub(r"[^a-zA-Z0-9_\-]+", "_", clip_row["title"]).strip("_") or f"clip_{clip_id}"
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{safe_name}_9x16.mp4"'
    return FileResponse(out_path, media_type="video/mp4", headers=headers)
