"""MCP server: tool registration by group and the entry point, over
stdio or HTTP.

stdio fd isolation is done by the SDK's `stdio_server`: while serving,
fd 0 reads the null device and fd 1 points at stderr, so FFmpeg children
and C libraries cannot corrupt the wire.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import importlib
import importlib.metadata
import logging
import os
import signal
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from mcp.server.subscriptions import InMemorySubscriptionBus, ResourceUpdated
from mcp.types import Icon
from pydantic import BaseModel

from fast_mcp_gears import config, http, jobs, media, safety
from fast_mcp_gears.prompts import PROMPTS
from fast_mcp_gears.tools import inspect, sessions

MAX_RESOURCE_BYTES = 64 * 1024 * 1024
_ICON = Icon(
    src="data:image/png;base64,"
    + base64.b64encode(Path(__file__).with_name("icon.png").read_bytes()).decode(),
    mime_type="image/png",
    sizes=["64x64"],
)

# Methods whose results can carry text from FFmpeg, URLs or errors.
_REDACTED_METHODS = frozenset({"tools/call", "resources/read", "prompts/get"})


async def redact_results(
    ctx: ServerRequestContext[Any, Any], call_next: CallNext
) -> HandlerResult:
    """Error mapping and redaction in one place: every string a tool,
    resource or prompt returns (including `ToolError` text) loses
    `FMM_SECRET_*` values and URL credentials.
    """
    result = await call_next(ctx)
    if result is None or ctx.method not in _REDACTED_METHODS:
        return result
    if isinstance(result, BaseModel):
        result = result.model_dump(by_alias=True, mode="json", exclude_none=True)
    cfg = config.settings()
    return safety.redact_obj(result, [*cfg.secrets.values(), *cfg.http_tokens])


class _RedactLogs(logging.Filter):
    """The SDK logs a failed tool or resource with its error text before
    `redact_results` runs.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            text = record.getMessage()
        except Exception:  # a malformed call: logging reports it itself
            return True
        if record.exc_info:
            text += "\n" + logging.Formatter().formatException(record.exc_info)
        cfg = config.settings()
        clean = safety.redact(text, [*cfg.secrets.values(), *cfg.http_tokens])
        if (
            clean != text
        ):  # else the record keeps its arguments and traceback for the handler to format
            record.msg, record.args, record.exc_info, record.exc_text = clean, (), None, None
        return True


_REDACT_LOGS = _RedactLogs()


async def _announce(bus: InMemorySubscriptionBus) -> None:
    """Tell subscribers once a second which session resources
    changed.
    """
    before: dict[str, Any] = {}
    while True:
        now = {}
        for job in jobs.all_jobs():
            snap = job.snapshot(with_result=False)
            now[job.id] = (snap.status, snap.elapsed_sec, job.feed and job.feed.count)
        changed = [i for i, state in now.items() if before.get(i) != state]
        for session_id in changed:
            await bus.publish(ResourceUpdated(uri=f"fmm://sessions/{session_id}"))
            if now[session_id][2]:
                await bus.publish(ResourceUpdated(uri=f"fmm://sessions/{session_id}/frame.jpg"))
        if changed or before.keys() != now.keys():
            await bus.publish(ResourceUpdated(uri="fmm://sessions"))
        before = now
        await asyncio.sleep(1)


def _session(session_id: str) -> jobs.Job:
    try:
        return jobs.get(session_id)
    except ToolError as e:
        raise ResourceError(str(e)) from None


def build() -> MCPServer:
    cfg = config.settings()
    bus = InMemorySubscriptionBus()

    @contextlib.asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[None]:
        announcer = asyncio.create_task(_announce(bus))
        try:
            yield
        finally:
            announcer.cancel()
            jobs.shutdown()  # blocks on purpose: no FFmpeg or partial file may outlive the server

    mcp = MCPServer(
        "fast-mcp-gears",
        title="Fast MCP Gears",
        version=importlib.metadata.version("fast-mcp-gears"),
        website_url="https://github.com/abhiTronix/fast-mcp-gears",
        icons=[_ICON],
        instructions=(
            "Video and audio tools built on VidGear and FFmpeg. Call system_info first: it "
            "lists the readable roots, the output directory, the FFmpeg build and the enabled "
            "toolsets. Long work returns a session_id instead of a result: follow it with "
            "get_session, stop it with close_session."
        ),
        lifespan=lifespan,
        subscriptions=bus,
        middleware=[redact_results],
        **http.auth(cfg),
    )
    for (
        handler
    ) in logging.getLogger().handlers:  # the SDK's stderr handler (it sets it up), or the host's
        handler.addFilter(_REDACT_LOGS)
    for group in config.TOOLSETS:  # imported only when enabled: `serve` pulls in a web stack
        if group in cfg.toolsets:
            tools = importlib.import_module(f"fast_mcp_gears.tools.{group}")
            for fn, ann in [
                *tools.TOOLS,
                *(getattr(tools, "DEVICE_TOOLS", ()) if cfg.allow_devices else ()),
            ]:
                mcp.add_tool(fn, annotations=ann)
    for fn, ann in sessions.TOOLS:
        mcp.add_tool(fn, annotations=ann)
    for fn, needs in PROMPTS:
        if needs <= cfg.toolsets:
            mcp.prompt()(fn)

    @mcp.resource("fmm://system", mime_type="application/json")
    def system() -> str:
        """Same as the system_info tool."""
        return inspect.system_info().model_dump_json()

    @mcp.resource("fmm://sessions", mime_type="application/json")
    async def session_list() -> str:
        """Same as the list_sessions tool. Subscribe to it to hear about
        changes.
        """
        return (await sessions.list_sessions()).model_dump_json()

    @mcp.resource("fmm://sessions/{session_id}", mime_type="application/json")
    async def session(session_id: str) -> str:
        """Same as the get_session tool, without images. Subscribe to it
        to hear about changes.
        """
        return _session(session_id).snapshot().model_dump_json()

    @mcp.resource("fmm://sessions/{session_id}/frame.jpg", mime_type="image/jpeg")
    def session_frame(session_id: str) -> bytes:
        """The newest frame of an open_source session."""
        feed = _session(session_id).feed
        if feed is None:
            raise ResourceError("This session has no picture; use one from open_source.")
        return media.to_jpeg(feed.frame, 1280)

    @mcp.resource("fmm://outputs/{+path}", mime_type="application/octet-stream")
    def outputs(path: str) -> bytes:
        """A file the server wrote, by its path relative to the output
        directory.
        """
        target = (cfg.output_dir / path).resolve()
        if not target.is_relative_to(cfg.output_dir) or not target.is_file():
            raise ResourceError(f"No output file {path!r}.")
        if target.stat().st_size > MAX_RESOURCE_BYTES:
            raise ResourceError(
                f"{path!r} is larger than {MAX_RESOURCE_BYTES >> 20} MiB; read it from disk."
            )
        return target.read_bytes()

    return mcp


def main() -> None:
    try:
        server = build()  # resolves and validates FFmpeg: fail fast
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(f"fast-mcp-gears: {e}")

    def terminate(*_: Any) -> None:
        jobs.shutdown(5)  # a broadcast or recording must not go on without its server
        os._exit(0)

    signal.signal(signal.SIGTERM, terminate)
    if config.settings().http_port:
        http.serve(server)
    else:
        server.run()
