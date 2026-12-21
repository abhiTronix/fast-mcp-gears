"""Long-running work: a job is a session with a handle.

`run()` starts the work in a thread and waits for it, reporting
progress. Work that outlives `FMM_MAX_SYNC_SECONDS`, or is started with
`background=True`, keeps running and the caller gets a `session_id` for
`get_session` / `close_session`.

`run_live()` starts a live session: work that only ends when its source
does, when it is closed, or at a time limit. Closing one is its normal
end, so it finishes its files instead of deleting them.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import functools
import secrets
import threading
import time
from collections.abc import Callable
from typing import Any, Generic, Literal, TypeVar

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ContentBlock, TextContent
from pydantic import BaseModel, Field

from fast_mcp_gears.config import settings

# ponytail: one deadline for every job, only there to end stalled
# sources; make it a setting if jobs legitimately run longer.
DEADLINE = 24 * 3600.0
# seconds to wait for a live session to come up before returning its
# handle anyway
LIVE_START = 45.0

T = TypeVar("T")
Status = Literal["queued", "running", "completed", "failed", "cancelled"]


class JobStatus(BaseModel, Generic[T]):
    session_id: str | None = Field(
        None,
        description="Handle for get_session / close_session; null when the result is already here",
    )
    kind: str = Field(description="Tool that started the work")
    status: Status
    progress: float | None = Field(None, description="0 to 1; null when the total is unknown")
    processed_sec: float = Field(0, description="Seconds of media processed")
    total_sec: float | None = None
    elapsed_sec: float = Field(0, description="Wall-clock seconds spent running")
    expires_in_sec: int | None = Field(
        None, description="When a finished session is forgotten; null while it runs"
    )
    error: str | None = Field(None, description="Why it failed, or which limit ended it")
    result: T | None = None


def principal() -> str | None:
    """Who is calling: the owner of the HTTP token, or None without
    one.
    """
    token = get_access_token()
    return token and token.client_id


class Cancelled(Exception):  # noqa: N818 - a stop, not an error
    """Raised inside the work once the job was stopped."""


class Job:
    """One unit of work. `work(job)` runs in a pool thread and returns
    `(data, content blocks)`; it must watch `job.cancel` or call
    `job.check()` regularly, and clean up its own files. A `live` one
    returns normally when cancelled, and calls `publish()` once it is
    up.
    """

    def __init__(
        self,
        kind: str,
        work: Callable[[Job], tuple[BaseModel, list[ContentBlock]]],
        live: bool = False,
    ):
        self.id = secrets.token_urlsafe(16)
        self.owner = principal()
        self.kind = kind
        self.work = work
        self.live = live
        self.feed: Any = None  # the live source an `open_source` session holds
        self.ready = threading.Event()  # a live session is up, or the work has ended
        self.status: Status = "queued"
        self.cancel = threading.Event()
        self.on_stop: Callable[[], Any] | None = None  # for work that cannot watch `cancel` itself
        self.future: concurrent.futures.Future[None]
        self.error: str | None = None
        self._limit: str | None = None  # the limit that ended it
        self._data: BaseModel | Callable[[], BaseModel] | None = None
        self._blocks: list[ContentBlock] = []
        self._processed = 0.0
        self._total: float | None = None
        self._started: float | None = None
        self._finished: float | None = None
        self.touched = 0.0  # last time it was looked at, or a live session did something

    def report(self, processed: float, total: float | None = None) -> None:
        """Progress in seconds of media. Never goes backwards."""
        self._processed = max(self._processed, processed)
        self._total = total if total and total > 0 else None
        self.touch()

    def touch(self) -> None:
        self.touched = time.monotonic()

    def publish(self, data: BaseModel | Callable[[], BaseModel] | None = None) -> None:
        """A live session is up. `data` is its result while it runs; a
        function gives fresh numbers.
        """
        self._data = data
        self.ready.set()

    def check(self) -> None:
        if self.cancel.is_set():
            raise Cancelled

    def stop(self) -> None:
        """Ask the work to end. Returns at once; wait on `future` for
        the cleanup.
        """
        self.cancel.set()
        if self.future.cancel():  # still queued: `_run` will never be called
            self._finish("cancelled", "Cancelled before it started.")
        elif self.on_stop:
            self.on_stop()

    def _finish(self, status: Status, error: str | None = None) -> None:
        self.error = error
        self.status = status
        self.touched = self._finished = time.monotonic()  # last: `done` implies the rest is set
        self.ready.set()

    def _watch(self, over: threading.Event) -> None:
        """Stop the work at its time limit, and a live session also when
        nothing uses it.
        """
        cfg = settings()
        limit, idle = (cfg.max_live_seconds, cfg.session_ttl) if self.live else (DEADLINE, None)
        while not over.wait(min(1.0, limit)):
            now = time.monotonic()
            if now - self._started >= limit:
                self._limit = f"Stopped after the {limit / 3600:g} h deadline."
            elif idle and now - self.touched > idle:
                self._limit = f"Stopped: nothing used it for {idle} s."
            else:
                continue
            self.stop()
            return

    def _run(self) -> None:
        self._started = self.touched = time.monotonic()
        self.status = "running"
        over = threading.Event()
        threading.Thread(target=self._watch, args=(over,), daemon=True, name="fmm-watch").start()
        try:
            self.check()
            self._data, self._blocks = self.work(self)
            self._finish("completed", self._limit)
        except BaseException as e:  # even SystemExit from a library: the job must not stay running
            if self._limit:
                self._finish("failed", self._limit)
            elif self.cancel.is_set():  # whatever the work raised, stopping it was the cause
                self._finish("cancelled", "Cancelled.")
            else:
                self._finish(
                    "failed", str(e) if isinstance(e, ToolError) else f"{type(e).__name__}: {e}"
                )
        finally:
            over.set()

    @property
    def done(self) -> bool:
        return self._finished is not None

    @property
    def expired(self) -> bool:
        """A queued or running job never expires: its TTL starts when it
        finishes.
        """
        return self.done and time.monotonic() - self.touched > settings().session_ttl

    def snapshot(self, with_result: bool = True) -> JobStatus[Any]:
        progress = min(self._processed / self._total, 0.99) if self._total else None
        ttl = settings().session_ttl - (time.monotonic() - self.touched) if self.done else None
        data = None
        if with_result:
            data = self._data() if callable(self._data) else self._data
        return JobStatus[Any](
            session_id=self.id,
            kind=self.kind,
            status=self.status,
            progress=1.0 if self.status == "completed" else progress and round(progress, 3),
            processed_sec=round(self._processed, 2),
            total_sec=self._total and round(self._total, 2),
            elapsed_sec=round((self._finished or time.monotonic()) - self._started, 2)
            if self._started
            else 0,
            expires_in_sec=None if ttl is None else max(0, int(ttl)),
            error=self.error,
            result=data and data.model_dump(mode="json"),
        )

    def to_result(self, delivered: bool = False) -> CallToolResult:
        """The job as a tool result. `delivered`: the caller has
        everything, so no handle.
        """
        snap = self.snapshot()
        if delivered:
            snap.session_id = snap.expires_in_sec = None
        return result(snap, *self._blocks)


def result(data: BaseModel, *blocks: ContentBlock) -> CallToolResult:
    """Content blocks for the model plus `data` as structured content
    and its JSON text mirror.
    """
    return CallToolResult(
        content=[*blocks, TextContent(text=data.model_dump_json())],
        structured_content=data.model_dump(mode="json"),
    )


# ------------------------------------------------------------- registry

_jobs: dict[str, Job] = {}
_lock = threading.RLock()  # re-entrant: the SIGTERM handler may interrupt its owner


@functools.cache
def _pool(workers: int, live: bool) -> concurrent.futures.ThreadPoolExecutor:
    """At most `FMM_MAX_JOBS` jobs run at once; the rest wait in the
    pool's queue. Live sessions never end by themselves, so they have a
    pool of their own with room for `FMM_MAX_SESSIONS`.
    """
    return concurrent.futures.ThreadPoolExecutor(workers, thread_name_prefix="fmm-job")


def _purge() -> None:
    # Expiry on access is enough: a finished job holds only its result,
    # and `_watch` ends live ones.
    for job in [j for j in _jobs.values() if j.expired]:
        del _jobs[job.id]


def start(
    kind: str, work: Callable[[Job], tuple[BaseModel, list[ContentBlock]]], live: bool = False
) -> Job:
    cfg = settings()
    job = Job(kind, work, live)
    with _lock:
        _purge()
        if sum(not j.done for j in _jobs.values()) >= cfg.max_sessions:
            raise ToolError(
                f"{cfg.max_sessions} sessions are already active (FMM_MAX_SESSIONS); "
                "wait for one to finish or stop one with close_session."
            )
        job.future = _pool(cfg.max_sessions if live else cfg.max_jobs, live).submit(job._run)
        _jobs[job.id] = job
    return job


def get(session_id: str) -> Job:
    with _lock:
        _purge()
        job = _jobs.get(session_id)
    if job is None or job.owner != principal():
        raise ToolError("Unknown or expired session_id; start the work again to get a new one.")
    job.touch()
    return job


def all_jobs() -> list[Job]:
    """Everyone's jobs. What a caller may see is `get` and
    `own_jobs`.
    """
    with _lock:
        _purge()
        return list(_jobs.values())


def own_jobs() -> list[Job]:
    return [j for j in all_jobs() if j.owner == principal()]


def forget(job: Job) -> None:
    with _lock:
        _jobs.pop(job.id, None)


def shutdown(timeout: float = 10) -> None:
    """Stop every job and wait until its FFmpeg is gone and its partial
    output is deleted.
    """
    with _lock:
        jobs = list(_jobs.values())
    for job in jobs:
        if not job.cancel.is_set():
            job.stop()
    concurrent.futures.wait([j.future for j in jobs], timeout)
    for job in jobs:  # only now: SIGTERM may call this again meanwhile, and must wait for them too
        forget(job)


async def run(
    ctx: Context,
    kind: str,
    work: Callable[[Job], tuple[BaseModel, list[ContentBlock]]],
    background: bool = False,
) -> CallToolResult:
    """Run `work` as a job. Returns its result when it ends within
    `FMM_MAX_SYNC_SECONDS`, else (or with `background`) a handle.
    Cancelling the tool call while it waits stops the job.
    """
    job = start(kind, work)
    if background:
        return job.to_result()
    limit = time.monotonic() + settings().max_sync_seconds
    future = asyncio.wrap_future(job.future)
    sent = 0.0
    try:
        while not future.done() and (left := limit - time.monotonic()) > 0:
            await asyncio.wait({future}, timeout=min(1.0, left))
            snap = job.snapshot(with_result=False)
            if not job.done and snap.processed_sec > sent:
                sent = snap.processed_sec
                await ctx.report_progress(sent, snap.total_sec, f"{kind}: {sent:g}s processed")
    except BaseException:
        job.stop()
        raise
    if not job.done:
        return job.to_result()
    forget(job)
    if job.status != "completed":
        raise ToolError(job.error or job.status)
    return job.to_result(delivered=True)


async def run_live(
    kind: str, work: Callable[[Job], tuple[BaseModel, list[ContentBlock]]]
) -> CallToolResult:
    """Start `work` as a live session and return its handle once it is
    up, or its error.
    """
    job = start(kind, work, live=True)
    try:
        await asyncio.to_thread(job.ready.wait, LIVE_START)
    except BaseException:
        job.stop()
        raise
    if job.status == "failed":
        forget(job)
        raise ToolError(job.error)
    return job.to_result()
