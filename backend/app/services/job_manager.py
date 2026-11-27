from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from collections.abc import AsyncGenerator, Callable, Coroutine
from typing import Any

from app.config import settings
from app.db import create_job_row, get_job_row, update_job_row


class JobManager:
    def __init__(self, max_concurrency: int | None = None) -> None:
        self._max_concurrency = max(1, max_concurrency or settings.max_concurrent_jobs)
        self._semaphore: asyncio.Semaphore | None = None
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._tasks: set[asyncio.Task[Any]] = set()

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self._max_concurrency)
        return self._semaphore

    def _format_job(self, row: dict[str, Any]) -> dict[str, Any]:
        result = None
        if row.get("result_json"):
            try:
                result = json.loads(row["result_json"])
            except json.JSONDecodeError:
                result = None
        return {
            "id": row["id"],
            "type": row["type"],
            "target_id": row["target_id"],
            "status": row["status"],
            "progress": float(row["progress"]),
            "message": row["message"],
            "result": result,
            "error": row.get("error"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _broadcast(self, job_payload: dict[str, Any]) -> None:
        job_id = job_payload["id"]
        for q in list(self._subscribers.get(job_id, ())):
            try:
                q.put_nowait(job_payload)
            except asyncio.QueueFull:
                pass

    async def publish_update(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress: float | None = None,
        message: str | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> dict[str, Any] | None:
        row = await update_job_row(
            job_id,
            status=status,
            progress=progress,
            message=message,
            result=result,
            error=error,
        )
        if row:
            payload = self._format_job(row)
            self._broadcast(payload)
            return payload
        return None

    async def submit(
        self,
        job_type: str,
        target_id: str,
        coro_factory: Callable[[str, Callable[[float, str], None]], Coroutine[Any, Any, dict[str, Any] | None]],
        initial_message: str = "Queued...",
    ) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        row = await create_job_row(job_id, job_type, target_id, initial_message)
        payload = self._format_job(row)

        loop = asyncio.get_running_loop()

        done_flag = False

        def sync_progress(progress: float, message: str) -> None:
            if done_flag:
                return
            asyncio.run_coroutine_threadsafe(
                self.publish_update(job_id, status="running", progress=progress, message=message),
                loop,
            )

        async def _runner() -> None:
            nonlocal done_flag
            sem = self._get_semaphore()
            async with sem:
                await self.publish_update(job_id, status="running", progress=2.0, message="Starting...")
                try:
                    result = await coro_factory(job_id, sync_progress)
                    done_flag = True
                    await self.publish_update(
                        job_id,
                        status="completed",
                        progress=100.0,
                        message="Completed",
                        result=result or {},
                    )
                except Exception as exc:  # noqa: BLE001
                    done_flag = True
                    await self.publish_update(
                        job_id,
                        status="failed",
                        message="Failed",
                        error=str(exc),
                    )

        task = asyncio.create_task(_runner())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return payload

    async def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = await get_job_row(job_id)
        return self._format_job(row) if row else None

    async def stream_job(self, job_id: str) -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._subscribers[job_id].add(queue)
        try:
            current = await self.get_job(job_id)
            if current:
                yield f"data: {json.dumps(current)}\n\n"
                if current["status"] in ("completed", "failed"):
                    return
            else:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                return

            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(item)}\n\n"
                    if item["status"] in ("completed", "failed"):
                        return
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    latest = await self.get_job(job_id)
                    if latest and latest["status"] in ("completed", "failed"):
                        yield f"data: {json.dumps(latest)}\n\n"
                        return
        finally:
            self._subscribers[job_id].discard(queue)
            if not self._subscribers[job_id]:
                self._subscribers.pop(job_id, None)


job_manager = JobManager()
