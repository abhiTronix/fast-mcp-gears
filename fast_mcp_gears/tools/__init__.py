"""Helpers shared by the tool groups: sources, outputs, the one-shot FFmpeg runner, result building."""

from __future__ import annotations

import asyncio
import mimetypes
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote

from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ContentBlock, ResourceLink, TextContent, ToolAnnotations
from pydantic import BaseModel, Field
from vidgear.gears.helper import run_ffmpeg

from .. import safety
from ..config import settings

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
READ_ONLY_OPEN = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=True)
WRITES = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
WRITES_OPEN = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True)

SOURCE_DOC = "A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included)."
OUTPUT_DOC = "Output file path, relative to the output directory."


def source(value: str) -> tuple[str, list[str]]:
    """`(input, input_options)` for a validated source; put the options right before `-i`."""
    cfg = settings()
    return safety.check_source(value, cfg.roots, cfg.allow_private_urls)


def output(path: str, overwrite: bool) -> Path:
    return safety.output_path(path, settings().output_dir, overwrite)


class OutputFile(BaseModel):
    path: str = Field(description="Absolute path on the server")
    uri: str = Field(description="fmm://outputs/... resource URI to read the file")
    mime_type: str
    size_bytes: int


def output_file(path: Path) -> OutputFile:
    rel = path.relative_to(settings().output_dir).as_posix()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return OutputFile(path=str(path), uri=f"fmm://outputs/{quote(rel)}", mime_type=mime, size_bytes=path.stat().st_size)


def link(f: OutputFile) -> ResourceLink:
    return ResourceLink(name=Path(f.path).name, uri=f.uri, mime_type=f.mime_type, size=f.size_bytes)


def result(data: BaseModel, *blocks: ContentBlock) -> CallToolResult:
    """Content blocks for the model plus `data` as structured content and its JSON text mirror."""
    return CallToolResult(
        content=[*blocks, TextContent(text=data.model_dump_json())],
        structured_content=data.model_dump(mode="json"),
    )


async def ffmpeg(args: list[str], out: Path) -> CallToolResult:
    """Run one FFmpeg process writing `out` (already validated), off the event loop, bounded by
    `FMM_MAX_SYNC_SECONDS`. If the call is cancelled, FFmpeg is stopped too. Returns the file as
    a resource link plus `OutputFile`.
    """
    cfg = settings()
    cmd = [cfg.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", *args, "-y", str(out)]
    cancel = threading.Event()
    # ponytail: synchronous with a hard timeout; progress and session-as-job handles arrive with jobs.py.
    try:
        proc = await asyncio.to_thread(run_ffmpeg, cmd, timeout=cfg.max_sync_seconds, cancel=cancel)
    except subprocess.TimeoutExpired:
        out.unlink(missing_ok=True)
        raise ToolError(f"FFmpeg timed out after {cfg.max_sync_seconds}s (FMM_MAX_SYNC_SECONDS).") from None
    finally:
        cancel.set()
    if proc.returncode != 0:
        out.unlink(missing_ok=True)
        raise ToolError(f"FFmpeg failed (exit {proc.returncode}): {proc.stderr.strip()[-1500:] or 'no output'}")
    f = output_file(out)
    return result(f, link(f))
