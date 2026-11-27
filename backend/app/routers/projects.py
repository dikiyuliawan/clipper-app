from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.auth import require_auth
from app.config import settings
from app.db import (
    create_clip_row,
    create_project_row,
    delete_project_row,
    get_project_row,
    list_clip_rows,
    list_project_rows,
    update_clip_row,
    update_project_row,
)
from app.models import (
    AiSuggestRequest,
    AutoSplitRequest,
    ClipCreateRequest,
    ClipOut,
    ProjectCreateRequest,
    ProjectOut,
    SubtitleSegment,
    SubtitleStyle,
    WordItem,
)
from app.services.highlighter import compute_auto_split_ranges, suggest_highlights
from app.services.job_manager import job_manager
from app.services.renderer import render_clip_mp4
from app.services.transcriber import transcribe_clip
from app.services.youtube import download_youtube_video, extract_thumbnail, probe_media


router = APIRouter(prefix="/api/projects", tags=["projects"], dependencies=[Depends(require_auth)])


def serialize_project(row: dict[str, Any]) -> ProjectOut:
    pid = row["id"]
    thumb_url = f"/api/projects/{pid}/thumbnail" if row.get("thumbnail_path") else None
    video_url = f"/api/projects/{pid}/video" if row.get("video_path") else None
    return ProjectOut(
        id=pid,
        source_type=row.get("source_type", "youtube"),
        youtube_url=row.get("youtube_url", ""),
        title=row["title"],
        channel=row.get("channel", ""),
        duration=float(row.get("duration") or 0.0),
        width=int(row.get("width") or 0),
        height=int(row.get("height") or 0),
        thumbnail_url=thumb_url,
        video_url=video_url,
        language=row.get("language", "auto"),
        whisper_model=row.get("whisper_model", settings.whisper_default_model),
        status=row["status"],
        error_message=row.get("error_message"),
        clip_count=int(row.get("clip_count") or 0),
        created_at=row["created_at"],
    )


def serialize_clip(row: dict[str, Any]) -> ClipOut:
    style_data = json.loads(row["style_json"]) if isinstance(row["style_json"], str) else row["style_json"]
    words_data = json.loads(row["words_json"]) if isinstance(row["words_json"], str) else row["words_json"]
    segs_data = json.loads(row["segments_json"]) if isinstance(row["segments_json"], str) else row["segments_json"]
    cid = row["id"]
    output_url = f"/api/clips/{cid}/output" if row.get("output_path") and Path(row["output_path"]).exists() else None
    start_t = float(row["start_time"])
    end_t = float(row["end_time"])
    return ClipOut(
        id=cid,
        project_id=row["project_id"],
        title=row["title"],
        start_time=start_t,
        end_time=end_t,
        duration=round(max(0.0, end_t - start_t), 2),
        framing_mode=row["framing_mode"],
        style=SubtitleStyle.model_validate(style_data),
        words=[WordItem.model_validate(w) for w in words_data],
        segments=[SubtitleSegment.model_validate(s) for s in segs_data],
        output_url=output_url,
        status=row["status"],
        error_message=row.get("error_message"),
        created_at=row["created_at"],
    )


def _is_valid_youtube_url(url: str) -> bool:
    pattern = r"(https?://)?(www\.|m\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)"
    return bool(re.search(pattern, url.strip(), re.IGNORECASE))


async def enqueue_clip_transcription(
    project_row: dict[str, Any],
    clip_row: dict[str, Any],
    *,
    language: str | None = None,
    whisper_model: str | None = None,
) -> dict[str, Any]:
    clip_id = clip_row["id"]
    project_id = project_row["id"]
    video_path = Path(project_row["video_path"])
    clip_dir = settings.projects_path / project_id / "clips" / clip_id
    style_data = json.loads(clip_row["style_json"]) if isinstance(clip_row["style_json"], str) else clip_row["style_json"]
    words_per_line = int(style_data.get("words_per_line", 3))
    lang = language or project_row.get("language") or "auto"
    model = whisper_model or project_row.get("whisper_model") or settings.whisper_default_model

    await update_clip_row(clip_id, {"status": "transcribing", "error_message": None})

    async def _run(_job_id: str, progress_cb: Any) -> dict[str, Any]:
        try:
            words, segments, detected_lang = await asyncio.to_thread(
                transcribe_clip,
                video_path,
                clip_dir,
                float(clip_row["start_time"]),
                float(clip_row["end_time"]),
                language=lang,
                model_size=model,
                words_per_line=words_per_line,
                progress_cb=progress_cb,
            )
            await update_clip_row(
                clip_id,
                {
                    "words_json": [w.model_dump() for w in words],
                    "segments_json": [s.model_dump() for s in segments],
                    "status": "transcribed",
                    "error_message": None,
                },
            )
            return {"clip_id": clip_id, "word_count": len(words), "language": detected_lang}
        except Exception as exc:
            await update_clip_row(clip_id, {"status": "error", "error_message": str(exc)})
            raise

    return await job_manager.submit("transcribe", clip_id, _run, initial_message="Queued for transcription...")


async def enqueue_clip_render(project_row: dict[str, Any], clip_row: dict[str, Any]) -> dict[str, Any]:
    clip_id = clip_row["id"]
    project_id = project_row["id"]
    video_path = Path(project_row["video_path"])
    clip_dir = settings.projects_path / project_id / "clips" / clip_id
    style = SubtitleStyle.model_validate(
        json.loads(clip_row["style_json"]) if isinstance(clip_row["style_json"], str) else clip_row["style_json"]
    )
    words_raw = json.loads(clip_row["words_json"]) if isinstance(clip_row["words_json"], str) else clip_row["words_json"]
    words = [WordItem.model_validate(w) for w in words_raw]

    await update_clip_row(clip_id, {"status": "rendering", "error_message": None})

    async def _run(_job_id: str, progress_cb: Any) -> dict[str, Any]:
        try:
            output_path = await asyncio.to_thread(
                render_clip_mp4,
                video_path,
                clip_dir,
                start_time=float(clip_row["start_time"]),
                end_time=float(clip_row["end_time"]),
                framing_mode=clip_row["framing_mode"],
                style=style,
                words=words,
                progress_cb=progress_cb,
            )
            await update_clip_row(
                clip_id,
                {
                    "output_path": str(output_path),
                    "status": "rendered",
                    "error_message": None,
                },
            )
            return {"clip_id": clip_id, "output_url": f"/api/clips/{clip_id}/output"}
        except Exception as exc:
            await update_clip_row(clip_id, {"status": "error", "error_message": str(exc)})
            raise

    return await job_manager.submit("render", clip_id, _run, initial_message="Queued for rendering...")


@router.get("", response_model=list[ProjectOut])
async def list_projects() -> list[ProjectOut]:
    rows = await list_project_rows()
    return [serialize_project(r) for r in rows]


@router.post("")
async def create_project(payload: ProjectCreateRequest) -> dict[str, Any]:
    url = payload.youtube_url.strip()
    if not _is_valid_youtube_url(url):
        raise HTTPException(status_code=400, detail="Please enter a valid YouTube video URL.")

    project_id = uuid.uuid4().hex[:12]
    project_dir = settings.projects_path / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    row = await create_project_row(
        {
            "id": project_id,
            "source_type": "youtube",
            "youtube_url": url,
            "title": "Downloading from YouTube...",
            "language": payload.language,
            "whisper_model": payload.whisper_model,
            "status": "downloading",
        }
    )

    async def _download_task(_job_id: str, progress_cb: Any) -> dict[str, Any]:
        try:
            meta = await asyncio.to_thread(download_youtube_video, url, project_dir, progress_cb)
            await update_project_row(
                project_id,
                {
                    "title": meta["title"],
                    "channel": meta["channel"],
                    "duration": meta["duration"],
                    "width": meta["width"],
                    "height": meta["height"],
                    "video_path": meta["video_path"],
                    "thumbnail_path": meta["thumbnail_path"],
                    "status": "ready",
                    "error_message": None,
                },
            )
            return {"project_id": project_id, "title": meta["title"]}
        except Exception as exc:
            await update_project_row(
                project_id,
                {"status": "error", "error_message": str(exc)},
            )
            raise

    job = await job_manager.submit("download", project_id, _download_task, initial_message="Starting YouTube download...")
    return {"project": serialize_project(row), "job": job}


@router.post("/upload")
async def upload_video_project(
    file: UploadFile = File(...),
    title: str = Form(""),
    language: str = Form("auto"),
    whisper_model: str = Form("small"),
) -> dict[str, Any]:
    filename = file.filename or "uploaded.mp4"
    ext = Path(filename).suffix.lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm", ".m4v"):
        raise HTTPException(status_code=400, detail="Supported formats: MP4, MOV, MKV, WEBM, M4V")

    project_id = uuid.uuid4().hex[:12]
    project_dir = settings.projects_path / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    target_video = project_dir / f"source{ext}"

    with target_video.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            out.write(chunk)

    try:
        media = await asyncio.to_thread(probe_media, target_video)
    except Exception as exc:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"Invalid video file: {exc}") from exc

    thumb_path = project_dir / "thumbnail.jpg"
    await asyncio.to_thread(extract_thumbnail, target_video, thumb_path, media["duration"])

    clean_title = title.strip() or Path(filename).stem
    row = await create_project_row(
        {
            "id": project_id,
            "source_type": "upload",
            "youtube_url": "",
            "title": clean_title,
            "channel": "Uploaded Video",
            "duration": media["duration"],
            "width": media["width"],
            "height": media["height"],
            "video_path": str(target_video),
            "thumbnail_path": str(thumb_path) if thumb_path.exists() else None,
            "language": language,
            "whisper_model": whisper_model,
            "status": "ready",
        }
    )
    return {"project": serialize_project(row)}


@router.get("/{project_id}")
async def get_project(project_id: str) -> dict[str, Any]:
    row = await get_project_row(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    clips = await list_clip_rows(project_id)
    return {
        "project": serialize_project(row),
        "clips": [serialize_clip(c) for c in clips],
    }


@router.delete("/{project_id}")
async def delete_project(project_id: str) -> dict[str, bool]:
    deleted = await delete_project_row(project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    project_dir = settings.projects_path / project_id
    shutil.rmtree(project_dir, ignore_errors=True)
    return {"deleted": True}


@router.get("/{project_id}/video")
async def stream_project_video(project_id: str) -> FileResponse:
    row = await get_project_row(project_id)
    if not row or not row.get("video_path"):
        raise HTTPException(status_code=404, detail="Video not ready")
    video_path = Path(row["video_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file missing on disk")
    return FileResponse(video_path, media_type="video/mp4")


@router.get("/{project_id}/thumbnail")
async def get_project_thumbnail(project_id: str) -> FileResponse:
    row = await get_project_row(project_id)
    if not row or not row.get("thumbnail_path"):
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    thumb_path = Path(row["thumbnail_path"])
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file missing")
    return FileResponse(thumb_path, media_type="image/jpeg")


@router.post("/{project_id}/clips")
async def create_clip(project_id: str, payload: ClipCreateRequest) -> dict[str, Any]:
    project_row = await get_project_row(project_id)
    if not project_row:
        raise HTTPException(status_code=404, detail="Project not found")
    if project_row["status"] != "ready" or not project_row.get("video_path"):
        raise HTTPException(status_code=400, detail="Project video is not ready yet")

    duration = float(project_row["duration"] or 0.0)
    start_t = max(0.0, payload.start_time)
    end_t = min(duration, payload.end_time) if duration > 0 else payload.end_time
    if end_t - start_t < 1.0:
        raise HTTPException(status_code=400, detail="Clip duration must be at least 1 second")

    clip_id = uuid.uuid4().hex[:12]
    clip_row = await create_clip_row(
        {
            "id": clip_id,
            "project_id": project_id,
            "title": payload.title.strip(),
            "start_time": round(start_t, 2),
            "end_time": round(end_t, 2),
            "framing_mode": payload.framing_mode,
            "style": payload.style.model_dump(),
            "status": "draft",
        }
    )

    job = None
    if payload.auto_transcribe:
        job = await enqueue_clip_transcription(
            project_row,
            clip_row,
            language=payload.language,
            whisper_model=payload.whisper_model,
        )
        clip_row["status"] = "transcribing"

    return {"clip": serialize_clip(clip_row), "job": job}


@router.post("/{project_id}/auto-split")
async def auto_split_project(project_id: str, payload: AutoSplitRequest) -> dict[str, Any]:
    project_row = await get_project_row(project_id)
    if not project_row:
        raise HTTPException(status_code=404, detail="Project not found")
    if project_row["status"] != "ready":
        raise HTTPException(status_code=400, detail="Project video is not ready yet")

    ranges = compute_auto_split_ranges(
        total_duration=float(project_row["duration"] or 0.0),
        segment_duration=payload.segment_duration,
        start_time=payload.start_time,
        end_time=payload.end_time,
        max_clips=payload.max_clips,
    )
    if not ranges:
        raise HTTPException(status_code=400, detail="No valid clip ranges could be generated")

    created_clips: list[ClipOut] = []
    jobs: list[dict[str, Any]] = []
    for idx, (s, e) in enumerate(ranges, start=1):
        clip_id = uuid.uuid4().hex[:12]
        clip_row = await create_clip_row(
            {
                "id": clip_id,
                "project_id": project_id,
                "title": f"Part {idx} ({int(s)}s - {int(e)}s)",
                "start_time": s,
                "end_time": e,
                "framing_mode": payload.framing_mode,
                "style": payload.style.model_dump(),
                "status": "draft",
            }
        )
        if payload.auto_transcribe:
            job = await enqueue_clip_transcription(project_row, clip_row)
            jobs.append(job)
            clip_row["status"] = "transcribing"
        created_clips.append(serialize_clip(clip_row))

    return {"clips": created_clips, "jobs": jobs}


@router.post("/{project_id}/suggest-highlights")
async def suggest_project_highlights(project_id: str, payload: AiSuggestRequest) -> dict[str, Any]:
    project_row = await get_project_row(project_id)
    if not project_row:
        raise HTTPException(status_code=404, detail="Project not found")
    if project_row["status"] != "ready":
        raise HTTPException(status_code=400, detail="Project video is not ready yet")

    project_dir = settings.projects_path / project_id
    suggestions = await asyncio.to_thread(
        suggest_highlights,
        project_row.get("youtube_url", ""),
        float(project_row.get("duration") or 0.0),
        project_dir,
        max_clips=payload.max_clips,
        min_duration=payload.min_duration,
        max_duration=payload.max_duration,
    )
    return {
        "suggestions": [s.model_dump() for s in suggestions],
        "gemini_enabled": bool(settings.gemini_api_key.strip()),
    }


@router.post("/{project_id}/render-all")
async def render_all_clips(project_id: str) -> dict[str, Any]:
    project_row = await get_project_row(project_id)
    if not project_row:
        raise HTTPException(status_code=404, detail="Project not found")
    if project_row["status"] != "ready":
        raise HTTPException(status_code=400, detail="Project video is not ready yet")

    clips = await list_clip_rows(project_id)
    if not clips:
        raise HTTPException(status_code=400, detail="No clips to render")

    jobs: list[dict[str, Any]] = []
    for clip_row in clips:
        job = await enqueue_clip_render(project_row, clip_row)
        jobs.append(job)
    return {"jobs": jobs}
