"""Edit and convert (group `edit`, PLAN §6.3): each tool is one FFmpeg process via `run_ffmpeg`."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import Field

from .. import safety
from ..config import settings
from . import OUTPUT_DOC, SOURCE_DOC, WRITES, WRITES_OPEN, OutputFile, ffmpeg
from . import output as _output
from . import source as _source

Source = Annotated[str, Field(description=SOURCE_DOC)]
Output = Annotated[str, Field(description=OUTPUT_DOC)]
Seconds = Annotated[float, Field(ge=0)]

H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
EVEN = "pad=ceil(iw/2)*2:ceil(ih/2)*2"  # yuv420p needs even sizes


def _span(start: float, end: float | None) -> list[str]:
    if end is not None and end <= start:
        raise ToolError("end must be greater than start.")
    return ["-t", f"{end - start:.3f}"] if end is not None else []


async def trim_video(
    source: Source,
    output: Output,
    start: Seconds = 0,
    end: Annotated[float | None, Field(gt=0, description="Default: end of the source")] = None,
    accurate: Annotated[bool, Field(
        description="Re-encode for a frame-exact cut; default copies streams and cuts on keyframes")] = False,
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Cut [start, end) seconds out of a video. Fast stream copy by default (starts at the keyframe
    before `start`); `accurate=true` re-encodes (H.264/AAC) for an exact cut.
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    codec = [*H264, "-c:a", "aac"] if accurate else ["-c", "copy", "-avoid_negative_ts", "make_zero"]
    return await ffmpeg(["-ss", f"{start:.3f}", *opts, "-i", src, *_span(start, end), *codec], out)


async def video_to_gif(
    source: Source,
    output: Output,
    start: Seconds = 0,
    end: Annotated[float | None, Field(gt=0)] = None,
    fps: Annotated[int, Field(ge=1, le=30)] = 12,
    width: Annotated[int, Field(ge=16, le=1920)] = 480,
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Make an animated GIF (looping, palette-optimised) from part of a video."""
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"
    args = ["-ss", f"{start:.3f}", *opts, "-i", src, *_span(start, end), "-vf", vf, "-loop", "0", "-f", "gif"]
    return await ffmpeg(args, out)


async def generate_test_video(
    output: Output,
    pattern: Literal["testsrc2", "smptebars", "mandelbrot", "life", "sierpinski", "gradients"] = "testsrc2",
    duration: Annotated[float, Field(gt=0, le=600)] = 5,
    width: Annotated[int, Field(ge=16, le=3840, multiple_of=2)] = 1280,
    height: Annotated[int, Field(ge=16, le=2160, multiple_of=2)] = 720,
    fps: Annotated[int, Field(ge=1, le=120)] = 30,
    with_audio: Annotated[bool, Field(description="Add a 440 Hz sine tone")] = False,
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Generate a synthetic H.264 test video from an FFmpeg pattern, optionally with a tone."""
    out = _output(output, overwrite)
    args = ["-f", "lavfi", "-i", f"{pattern}=size={width}x{height}:rate={fps}"]
    if with_audio:
        args += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-c:a", "aac"]
    return await ffmpeg([*args, "-t", f"{duration:.3f}", *H264], out)


AUDIO_CODECS = {
    "copy": "copy", "aac": "aac", "mp3": "libmp3lame", "opus": "libopus", "flac": "flac", "wav": "pcm_s16le",
}


async def extract_audio(
    source: Source,
    output: Annotated[str, Field(
        description=f"{OUTPUT_DOC} The extension picks the container (.m4a, .mp3, .opus, .flac, .wav, .mka).")],
    codec: Literal["copy", "aac", "mp3", "opus", "flac", "wav"] = "copy",
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Extract the audio track of a video. `copy` keeps the original audio without re-encoding (the
    container must support its codec, e.g. AAC in .m4a/.mka).
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    return await ffmpeg([*opts, "-i", src, "-vn", "-sn", "-dn", "-c:a", AUDIO_CODECS[codec]], out)


async def replace_audio(
    video: Source,
    audio: Annotated[str, Field(description="Audio source (file or URL); its first audio track is used")],
    output: Output,
    offset_sec: Annotated[float, Field(ge=-3600, le=3600, description="Delay (+) or advance (-) the audio")] = 0,
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Replace a video's audio with another track. Video is copied as is; audio is encoded to AAC;
    the result ends with the shorter input.
    """
    v_src, v_opts = await asyncio.to_thread(_source, video)
    a_src, a_opts = await asyncio.to_thread(_source, audio)
    out = _output(output, overwrite)
    shift = ["-itsoffset", f"{offset_sec:.3f}"] if offset_sec else []
    args = [*v_opts, "-i", v_src, *shift, *a_opts, "-i", a_src,
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-shortest"]
    return await ffmpeg(args, out)


_SEQ = re.compile(r"%0?\d*d")


async def images_to_video(
    pattern: Annotated[str, Field(description=(
        "Images under the readable roots: a numbered sequence (frames/img_%03d.png), a glob "
        "(frames/*.jpg, not on Windows) or one image (cover.png, shown for `duration` seconds)."
    ))],
    output: Output,
    fps: Annotated[float, Field(gt=0, le=120)] = 25,
    duration: Annotated[float, Field(gt=0, le=3600, description="Only for a single image")] = 5,
    filters: list[safety.FilterOp] | None = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, OutputFile]:
    """Turn an image sequence, or a single still, into an H.264 video. Optional typed `filters`
    (scale, crop, text, ...) apply to every frame.
    """
    cfg = settings()
    p = Path(pattern)
    name = p.name
    if any(c in str(p.parent) for c in "*?[%"):
        raise ToolError("Wildcards and %d are only allowed in the file name, not in folders.")
    folder = safety.input_path(str(p.parent), cfg.roots)
    if not folder.is_dir():
        raise ToolError(f"{str(p.parent)!r} is not a folder.")
    rate = ["-framerate", f"{fps:g}"]
    if any(c in name for c in "*?["):
        if os.name == "nt":
            raise ToolError("Glob patterns need FFmpeg's glob support, which Windows builds lack; use %03d.")
        matches = [m.resolve() for m in folder.glob(name)]
        if not matches:
            raise ToolError(f"No files match {pattern!r}.")
        if not all(any(m.is_relative_to(r) for r in cfg.roots) for m in matches):
            raise ToolError(f"Some files matching {pattern!r} link outside the readable roots.")
        inp = ["-pattern_type", "glob", *rate, "-i", str(folder / name)]
    elif _SEQ.search(name):
        # ponytail: numbered files are not resolved one by one, so a symlinked frame can point outside the roots.
        inp = [*rate, "-i", str(folder / name)]
    else:
        image, _ = safety.check_source(str(folder / name), cfg.roots)
        inp = ["-loop", "1", *rate, "-i", image, "-t", f"{duration:.3f}"]
    out = _output(output, overwrite)
    vf = ",".join(filter(None, [safety.compile_filters(filters or []), EVEN]))
    # -f image2 before -i: only image files are read, never a playlist that points elsewhere.
    return await ffmpeg(["-f", "image2", "-protocol_whitelist", "file", *inp, "-vf", vf, *H264], out)


TOOLS = [
    (trim_video, WRITES_OPEN),
    (video_to_gif, WRITES_OPEN),
    (generate_test_video, WRITES),
    (extract_audio, WRITES_OPEN),
    (replace_audio, WRITES_OPEN),
    (images_to_video, WRITES),
]
