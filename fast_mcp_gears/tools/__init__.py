"""Helpers shared by the tool groups: sources, probing, outputs, the
one-shot FFmpeg job.
"""

from __future__ import annotations

import contextlib
import importlib.util
import mimetypes
import os
import re
import secrets
import threading
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from deffcode import Sourcer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ResourceLink, ToolAnnotations
from pydantic import BaseModel, Field
from vidgear.gears import FFGear, WriteGear
from vidgear.gears.helper import run_ffmpeg

from fast_mcp_gears import jobs, safety
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import result as result

# Not in every platform's mime table.
mimetypes.add_type("application/dash+xml", ".mpd")
mimetypes.add_type("application/vnd.apple.mpegurl", ".m3u8")
mimetypes.add_type("video/mp2t", ".ts")
mimetypes.add_type("video/iso.segment", ".m4s")

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
READ_ONLY_OPEN = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=True)
WRITES = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
)
WRITES_OPEN = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)

READ_TIMEOUT = 30.0  # seconds to wait for a decoded frame (stalled URLs)

SOURCE_DOC = (
    "A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included)."
)
OUTPUT_DOC = "Output file path, relative to the output directory."
Background = Annotated[
    bool,
    Field(
        description="Return a session_id at once instead of waiting; read the result with "
        "get_session"
    ),
]


def source(value: str) -> tuple[str, list[str]]:
    """`(input, input_options)` for a validated source; put the options
    right before `-i`.
    """
    cfg = settings()
    return safety.check_source(value, cfg.roots, cfg.allow_private_urls)


def probe(src: str, opts: list[str], stream: int = 0) -> dict[str, Any]:
    """DeFFcode Sourcer metadata of a validated source. `stream`: which
    video stream it describes.
    """
    try:
        sourcer = Sourcer(
            src, custom_ffmpeg=settings().ffmpeg, verbose=False, **{"-ffprefixes": opts}
        )
        return sourcer.probe_stream((stream, 0)).retrieve_metadata()
    except (RuntimeError, ValueError, AssertionError) as e:
        raise ToolError(f"Cannot probe source: {e}") from None


def display_size(meta: dict[str, Any]) -> tuple[int, int]:
    """(width, height) of decoded frames: the probed size is the stored
    one, before rotation.
    """
    w, h = meta["source_video_resolution"]
    return (h, w) if abs(meta.get("source_video_orientation") or 0) % 180 == 90 else (w, h)


@contextlib.contextmanager
def decoder(
    src: str, opts: list[str], frame_format: str = "bgr24", **params: Any
) -> Iterator[FFGear]:
    """A started FFGear; `opts` go right before `-i`. Read it with
    `frames_of`.
    """
    try:
        gear = FFGear(
            source=src,
            frame_format=frame_format,
            custom_ffmpeg=settings().ffmpeg,
            **{"-ffprefixes": opts, **params},
        )
    except (RuntimeError, ValueError) as e:
        raise ToolError(f"Cannot decode the source: {e}") from None
    try:
        yield gear.start()
    finally:
        gear.stop()


def frames_of(gear: FFGear) -> Iterator[Any]:
    try:
        while (frame := gear.read(timeout=READ_TIMEOUT)) is not None:
            yield frame
    except TimeoutError:
        raise ToolError(f"The source delivered no frame for {READ_TIMEOUT:g}s.") from None


def output(path: str, overwrite: bool) -> Path:
    return safety.output_path(path, settings().output_dir, overwrite)


def secret(name: str) -> str:
    """The value of `FMM_SECRET_<name>`. Results never show it: they are
    all redacted.
    """
    secrets = settings().secrets
    if name not in secrets:
        raise ToolError(
            f"No secret {name!r}; set FMM_SECRET_{name}. Known: {sorted(secrets) or 'none'}."
        )
    return secrets[name]


def needs(module: str) -> None:
    if importlib.util.find_spec(module) is None:
        raise ToolError(
            f"This tool needs {module}; install the server with its `live` extra: "
            "fast-mcp-gears[live]."
        )


class OutputFile(BaseModel):
    path: str = Field(description="Absolute path on the server")
    uri: str = Field(description="fmm://outputs/... resource URI to read the file")
    mime_type: str
    size_bytes: int


def output_file(path: Path) -> OutputFile:
    rel = path.relative_to(settings().output_dir).as_posix()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return OutputFile(
        path=str(path),
        uri=f"fmm://outputs/{quote(rel)}",
        mime_type=mime,
        size_bytes=path.stat().st_size,
    )


def link(f: OutputFile) -> ResourceLink:
    return ResourceLink(
        name=Path(f.path).name, uri=f.uri, mime_type=f.mime_type, size=f.size_bytes
    )


@contextlib.contextmanager
def staged(out: Path) -> Iterator[Path]:
    """A hidden temporary path next to `out`, moved over it only on
    success. A failed, cancelled or killed run never leaves a partial
    file under the final name, nor damages the file it replaces.
    """
    tmp = out.with_name(
        f".{secrets.token_hex(4)}.{out.name}"
    )  # keeps the extension: FFmpeg reads it
    try:
        yield tmp
        os.replace(tmp, out)
    except ToolError as e:
        raise ToolError(str(e).replace(tmp.name, out.name)) from None
    finally:
        tmp.unlink(missing_ok=True)


def encode(
    target: str, frames: Iterable[Any], params: dict[str, Any], patience: float | None = None
) -> None:
    """Encode BGR frames to a file or URL with WriteGear. `patience`:
    seconds FFmpeg gets to finish after the last frame; a run that stops
    early always gets 2.
    """
    writer = WriteGear(target, custom_ffmpeg=settings().ffmpeg, logging=False, **params)
    grace: float | None = 2
    try:
        for frame in frames:
            writer.write(frame)
        grace = patience
    except (ValueError, OSError) as e:
        raise ToolError(f"Encoding failed: {str(e)[-1500:]}") from None
    finally:
        writer.close(grace)
    if writer.returncode != 0:
        raise ToolError(
            "Encoding failed: " + ("\n".join(writer.stderr_tail)[-1500:] or "no frames")
        )


_ERROR = re.compile(r"(?:\[[^\]]* @ [^\]]*\] )?\[(?:error|fatal|panic)\] (.*)")


def run(
    args: list[str],
    progress: Callable[[float, float], None],
    cancel: threading.Event,
    log_lines: int = 200,
) -> str:
    """Run FFmpeg once; a failure raises `ToolError` with FFmpeg's own
    error lines. A cancelled run returns normally: FFmpeg closes its
    output on SIGTERM. Returns the last `log_lines` of FFmpeg's log.
    """
    # level+info: `Duration:`/`time=` lines for progress, and errors
    # marked as such
    cmd = [settings().ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "level+info", *args]
    proc = run_ffmpeg(cmd, progress=progress, cancel=cancel, tail_lines=log_lines)
    if proc.returncode != 0 and not cancel.is_set():
        lines = proc.stderr.splitlines()
        errors = [m[1] for line in lines if (m := _ERROR.match(line))] or lines[-5:]
        raise ToolError(
            f"FFmpeg failed (exit {proc.returncode}): "
            f"{chr(10).join(errors)[-1500:] or 'no output'}"
        )
    return proc.stderr


async def ffmpeg(
    ctx: Context,
    kind: str,
    args: list[str],
    out: Path,
    *,
    start: float = 0,
    total: float | None = None,
    background: bool = False,
) -> CallToolResult:
    """Run one FFmpeg process writing `out` (already validated) as a
    job. `total` is the expected output length in seconds; without it,
    progress uses the first input's duration minus `start`.
    """

    def work(job: jobs.Job):
        def progress(done: float, duration: float) -> None:
            job.report(done, total or duration - start)

        with staged(out) as tmp:
            run([*args, "-y", str(tmp)], progress, job.cancel)
            job.check()
        f = output_file(out)
        return f, [link(f)]

    return await jobs.run(ctx, kind, work, background)
