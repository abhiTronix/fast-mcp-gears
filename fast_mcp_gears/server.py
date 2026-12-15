"""MCP server: tool registration by group and the stdio entry point (PLAN §4.1, §4.6).

stdio fd isolation (§4.6) is done by the SDK's `stdio_server`: while serving, fd 0 reads the null
device and fd 1 points at stderr, so FFmpeg children and C libraries cannot corrupt the wire.
"""

from __future__ import annotations

import contextlib
import importlib.metadata
import sys
from collections.abc import AsyncIterator
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError
from pydantic import BaseModel

from . import config, jobs, safety
from .prompts import PROMPTS
from .tools import edit, frames, inspect, sessions

GROUPS = {"inspect": inspect.TOOLS, "frames": frames.TOOLS, "edit": edit.TOOLS}
MAX_RESOURCE_BYTES = 64 * 1024 * 1024

# Methods whose results can carry text from FFmpeg, URLs or errors.
_REDACTED_METHODS = frozenset({"tools/call", "resources/read", "prompts/get"})


async def redact_results(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    """Error mapping and redaction in one place: every string a tool, resource or prompt returns
    (including `ToolError` text) loses `FMM_SECRET_*` values and URL credentials (§4.8).
    """
    result = await call_next(ctx)
    if result is None or ctx.method not in _REDACTED_METHODS:
        return result
    if isinstance(result, BaseModel):
        result = result.model_dump(by_alias=True, mode="json", exclude_none=True)
    return safety.redact_obj(result, list(config.settings().secrets.values()))


@contextlib.asynccontextmanager
async def _lifespan(_: MCPServer) -> AsyncIterator[None]:
    try:
        yield
    finally:
        jobs.shutdown()  # blocks on purpose: no FFmpeg or partial file may outlive the server


def build() -> MCPServer:
    cfg = config.settings()
    mcp = MCPServer(
        "fast-mcp-gears",
        version=importlib.metadata.version("fast-mcp-gears"),
        instructions=(
            "Video and audio tools built on VidGear and FFmpeg. Call system_info first: it lists the "
            "readable roots, the output directory, the FFmpeg build and the enabled toolsets. Long work "
            "returns a session_id instead of a result: follow it with get_session, stop it with close_session."
        ),
        lifespan=_lifespan,
        middleware=[redact_results],
    )
    for group in sorted(cfg.toolsets):
        for fn, ann in GROUPS.get(group, ()):
            mcp.add_tool(fn, annotations=ann)
    for fn, ann in sessions.TOOLS:
        mcp.add_tool(fn, annotations=ann)
    for fn, needs in PROMPTS:
        if needs <= cfg.toolsets:
            mcp.prompt()(fn)
    if "frames" in cfg.toolsets and cfg.allow_devices:
        for fn, ann in frames.DEVICE_TOOLS:
            mcp.add_tool(fn, annotations=ann)

    @mcp.resource("fmm://system", mime_type="application/json")
    async def system() -> str:
        """Same as the system_info tool."""
        return (await inspect.system_info()).model_dump_json()

    @mcp.resource("fmm://outputs/{+path}", mime_type="application/octet-stream")
    def outputs(path: str) -> bytes:
        """A file the server wrote, by its path relative to the output directory."""
        target = (cfg.output_dir / path).resolve()
        if not target.is_relative_to(cfg.output_dir) or not target.is_file():
            raise ResourceError(f"No output file {path!r}.")
        if target.stat().st_size > MAX_RESOURCE_BYTES:
            raise ResourceError(f"{path!r} is larger than {MAX_RESOURCE_BYTES >> 20} MiB; read it from disk.")
        return target.read_bytes()

    return mcp


def main() -> None:
    try:
        server = build()  # resolves and validates FFmpeg: fail fast (§4.6)
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(f"fast-mcp-gears: {e}")
    server.run()
