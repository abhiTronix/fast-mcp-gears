"""Session handles (PLAN §4.3-4.4, §6.4 #28-30): always registered, because every job can return one."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from mcp_types import CallToolResult, ToolAnnotations
from pydantic import BaseModel, Field

from .. import jobs
from . import READ_ONLY

SessionId = Annotated[str, Field(description="session_id returned by the tool that started the work")]


async def get_session(session_id: SessionId) -> Annotated[CallToolResult, jobs.JobStatus[dict[str, Any]]]:
    """Check on a long-running job: status, progress, and the result (file links, images) once it
    is completed. A finished session is forgotten some time after the last look (`expires_in_sec`).
    """
    return jobs.get(session_id).to_result()


class SessionList(BaseModel):
    sessions: list[jobs.JobStatus[None]] = Field(description="Without results; get one with get_session")


async def list_sessions() -> SessionList:
    """List queued, running and recently finished jobs."""
    return SessionList(
        sessions=[jobs.JobStatus[None](**j.snapshot(with_result=False).model_dump()) for j in jobs.all_jobs()]
    )


async def close_session(session_id: SessionId) -> Annotated[CallToolResult, jobs.JobStatus[dict[str, Any]]]:
    """Cancel a job, or drop a finished one, and return its final state. Cancelling stops FFmpeg and
    removes the unfinished output; files of a completed job stay.
    """
    job = jobs.get(session_id)
    if not job.done:
        job.stop()
        await asyncio.wait({asyncio.wrap_future(job.future)}, timeout=10)
    if job.done:
        jobs.forget(job)
    return job.to_result(delivered=job.done)


TOOLS = [
    (get_session, READ_ONLY),
    (list_sessions, READ_ONLY),
    (close_session, ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)),
]
