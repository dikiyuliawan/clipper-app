from __future__ import annotations

import asyncio
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.auth import is_auth_enabled
from app.config import FONTS_DIR, settings
from app.db import delete_project_row, init_db, list_project_rows
from app.routers import auth, clips, jobs, projects


async def _cleanup_expired_projects() -> None:
    if settings.retention_hours <= 0:
        return
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.retention_hours)
    rows = await list_project_rows()
    for row in rows:
        try:
            created = datetime.fromisoformat(row["created_at"])
            if created < cutoff:
                await delete_project_row(row["id"])
                shutil.rmtree(settings.projects_path / row["id"], ignore_errors=True)
        except Exception:
            continue


async def _retention_loop() -> None:
    while True:
        await _cleanup_expired_projects()
        await asyncio.sleep(1800)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    await init_db()
    cleanup_task = None
    if settings.retention_hours > 0:
        cleanup_task = asyncio.create_task(_retention_loop())
    try:
        yield
    finally:
        if cleanup_task:
            cleanup_task.cancel()


app = FastAPI(
    title="Clipper App API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FONTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/fonts", StaticFiles(directory=str(FONTS_DIR)), name="fonts")

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(clips.router)
app.include_router(jobs.router)


@app.get("/api/health")
async def health_check() -> dict[str, object]:
    ffmpeg_ok = bool(Path(settings.resolved_ffmpeg).exists() or shutil.which(settings.resolved_ffmpeg))
    return {
        "status": "ok",
        "ffmpeg": ffmpeg_ok,
        "auth_required": is_auth_enabled(),
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "whisper_default_model": settings.whisper_default_model,
    }


@app.get("/api/fonts")
async def list_fonts() -> dict[str, object]:
    bundled = sorted(p.name for p in FONTS_DIR.glob("*.ttf"))
    return {
        "fonts": [
            {"family": "Montserrat", "file": "Montserrat.ttf"},
            {"family": "Poppins", "file": "Poppins-Bold.ttf"},
            {"family": "Bebas Neue", "file": "BebasNeue-Regular.ttf"},
            {"family": "Inter", "file": "Inter.ttf"},
        ],
        "bundled_files": bundled,
    }
