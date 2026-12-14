"""MCP server: tool registration by group and the stdio entry point (PLAN §4.1, §4.6).

stdio fd isolation (§4.6) is done by the SDK's `stdio_server`: while serving, fd 0 reads the null
device and fd 1 points at stderr, so FFmpeg children and C libraries cannot corrupt the wire.
"""

from __future__ import annotations

import importlib.metadata
import sys
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel

from . import config, safety
from .tools import inspect

GROUPS = {"inspect": inspect.TOOLS}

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


def build() -> MCPServer:
    cfg = config.settings()
    mcp = MCPServer(
        "fast-mcp-gears",
        version=importlib.metadata.version("fast-mcp-gears"),
        instructions=(
            "Video and audio tools built on VidGear and FFmpeg. Call system_info first: it lists the "
            "readable roots, the output directory, the FFmpeg build and the enabled toolsets."
        ),
        middleware=[redact_results],
    )
    for group in sorted(cfg.toolsets):
        for fn, annotations in GROUPS.get(group, ()):
            mcp.add_tool(fn, annotations=annotations)
    return mcp


def main() -> None:
    try:
        server = build()  # resolves and validates FFmpeg: fail fast (§4.6)
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(f"fast-mcp-gears: {e}")
    server.run()


if __name__ == "__main__":
    main()
