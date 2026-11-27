from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from app.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db(db_path: Path | None = None) -> None:
    target = db_path or settings.db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(target) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA foreign_keys=ON;")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL DEFAULT 'youtube',
                youtube_url TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                channel TEXT NOT NULL DEFAULT '',
                duration REAL NOT NULL DEFAULT 0,
                width INTEGER NOT NULL DEFAULT 0,
                height INTEGER NOT NULL DEFAULT 0,
                thumbnail_path TEXT,
                video_path TEXT,
                language TEXT NOT NULL DEFAULT 'auto',
                whisper_model TEXT NOT NULL DEFAULT 'small',
                status TEXT NOT NULL DEFAULT 'downloading',
                error_message TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                title TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                framing_mode TEXT NOT NULL DEFAULT 'face_track',
                style_json TEXT NOT NULL,
                words_json TEXT NOT NULL DEFAULT '[]',
                segments_json TEXT NOT NULL DEFAULT '[]',
                output_path TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                error_message TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                progress REAL NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '',
                result_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        await db.commit()


async def get_db() -> aiosqlite.Connection:
    db = await aiosqlite.connect(settings.db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys=ON;")
    return db


async def create_project_row(data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    row = {
        "id": data["id"],
        "source_type": data.get("source_type", "youtube"),
        "youtube_url": data.get("youtube_url", ""),
        "title": data.get("title", "Untitled Video"),
        "channel": data.get("channel", ""),
        "duration": float(data.get("duration", 0.0)),
        "width": int(data.get("width", 0)),
        "height": int(data.get("height", 0)),
        "thumbnail_path": data.get("thumbnail_path"),
        "video_path": data.get("video_path"),
        "language": data.get("language", "auto"),
        "whisper_model": data.get("whisper_model", settings.whisper_default_model),
        "status": data.get("status", "downloading"),
        "error_message": data.get("error_message"),
        "created_at": data.get("created_at", now),
    }
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO projects (
                id, source_type, youtube_url, title, channel, duration,
                width, height, thumbnail_path, video_path, language,
                whisper_model, status, error_message, created_at
            ) VALUES (
                :id, :source_type, :youtube_url, :title, :channel, :duration,
                :width, :height, :thumbnail_path, :video_path, :language,
                :whisper_model, :status, :error_message, :created_at
            )
            """,
            row,
        )
        await db.commit()
        return row
    finally:
        await db.close()


async def update_project_row(project_id: str, updates: dict[str, Any]) -> None:
    if not updates:
        return
    cols = ", ".join(f"{k} = :{k}" for k in updates)
    params = dict(updates)
    params["id"] = project_id
    db = await get_db()
    try:
        await db.execute(f"UPDATE projects SET {cols} WHERE id = :id", params)
        await db.commit()
    finally:
        await db.close()


async def get_project_row(project_id: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT p.*, (SELECT COUNT(*) FROM clips c WHERE c.project_id = p.id) AS clip_count
            FROM projects p
            WHERE p.id = ?
            """,
            (project_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


async def list_project_rows() -> list[dict[str, Any]]:
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT p.*, (SELECT COUNT(*) FROM clips c WHERE c.project_id = p.id) AS clip_count
            FROM projects p
            ORDER BY p.created_at DESC
            """
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def delete_project_row(project_id: str) -> bool:
    db = await get_db()
    try:
        cur = await db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()


async def create_clip_row(data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    row = {
        "id": data["id"],
        "project_id": data["project_id"],
        "title": data["title"],
        "start_time": float(data["start_time"]),
        "end_time": float(data["end_time"]),
        "framing_mode": data.get("framing_mode", "face_track"),
        "style_json": json.dumps(data["style"]) if not isinstance(data["style"], str) else data["style"],
        "words_json": json.dumps(data.get("words", [])),
        "segments_json": json.dumps(data.get("segments", [])),
        "output_path": data.get("output_path"),
        "status": data.get("status", "draft"),
        "error_message": data.get("error_message"),
        "created_at": data.get("created_at", now),
    }
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO clips (
                id, project_id, title, start_time, end_time, framing_mode,
                style_json, words_json, segments_json, output_path,
                status, error_message, created_at
            ) VALUES (
                :id, :project_id, :title, :start_time, :end_time, :framing_mode,
                :style_json, :words_json, :segments_json, :output_path,
                :status, :error_message, :created_at
            )
            """,
            row,
        )
        await db.commit()
        return row
    finally:
        await db.close()


async def update_clip_row(clip_id: str, updates: dict[str, Any]) -> None:
    if not updates:
        return
    serialized: dict[str, Any] = {}
    for k, v in updates.items():
        if k in ("style_json", "words_json", "segments_json") and not isinstance(v, str):
            serialized[k] = json.dumps(v)
        else:
            serialized[k] = v
    cols = ", ".join(f"{k} = :{k}" for k in serialized)
    serialized["id"] = clip_id
    db = await get_db()
    try:
        await db.execute(f"UPDATE clips SET {cols} WHERE id = :id", serialized)
        await db.commit()
    finally:
        await db.close()


async def get_clip_row(clip_id: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM clips WHERE id = ?", (clip_id,))
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


async def list_clip_rows(project_id: str) -> list[dict[str, Any]]:
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT * FROM clips WHERE project_id = ? ORDER BY start_time ASC, created_at ASC",
            (project_id,),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def delete_clip_row(clip_id: str) -> bool:
    db = await get_db()
    try:
        cur = await db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()


async def create_job_row(job_id: str, job_type: str, target_id: str, message: str = "Queued") -> dict[str, Any]:
    now = utc_now_iso()
    row = {
        "id": job_id,
        "type": job_type,
        "target_id": target_id,
        "status": "queued",
        "progress": 0.0,
        "message": message,
        "result_json": None,
        "error": None,
        "created_at": now,
        "updated_at": now,
    }
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO jobs (id, type, target_id, status, progress, message, result_json, error, created_at, updated_at)
            VALUES (:id, :type, :target_id, :status, :progress, :message, :result_json, :error, :created_at, :updated_at)
            """,
            row,
        )
        await db.commit()
        return row
    finally:
        await db.close()


async def update_job_row(
    job_id: str,
    *,
    status: str | None = None,
    progress: float | None = None,
    message: str | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any] | None:
    updates: dict[str, Any] = {"updated_at": utc_now_iso()}
    if status is not None:
        updates["status"] = status
    if progress is not None:
        updates["progress"] = round(max(0.0, min(100.0, float(progress))), 1)
    if message is not None:
        updates["message"] = message
    if result is not None:
        updates["result_json"] = json.dumps(result)
    if error is not None:
        updates["error"] = error

    cols = ", ".join(f"{k} = :{k}" for k in updates)
    updates["id"] = job_id
    db = await get_db()
    try:
        await db.execute(f"UPDATE jobs SET {cols} WHERE id = :id", updates)
        await db.commit()
        cur = await db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


async def get_job_row(job_id: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()
