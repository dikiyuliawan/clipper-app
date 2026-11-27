from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.auth import require_auth
from app.models import JobOut
from app.services.job_manager import job_manager


router = APIRouter(prefix="/api/jobs", tags=["jobs"], dependencies=[Depends(require_auth)])


@router.get("/{job_id}", response_model=JobOut)
async def get_job_status(job_id: str) -> JobOut:
    job = await job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobOut.model_validate(job)


@router.get("/{job_id}/stream")
async def stream_job_status(job_id: str) -> StreamingResponse:
    return StreamingResponse(
        job_manager.stream_job(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
