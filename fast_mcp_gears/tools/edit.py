"""Edit, convert and package (group `edit`). Every tool is a job: one
FFmpeg process, except `stabilize_video` (frames pass through Python, or
two FFmpeg passes for vid.stab), `remove_silence` (two FFmpeg passes)
and `package_adaptive_stream` (StreamGear).
"""

from __future__ import annotations

import asyncio
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field
from vidgear.gears import StreamGear
from vidgear.gears.stabilizer import Stabilizer, StabilizerMode

from fast_mcp_gears import encoders, jobs, safety
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import (
    OUTPUT_DOC,
    SOURCE_DOC,
    WRITES,
    WRITES_OPEN,
    Background,
    OutputFile,
    decoder,
    display_size,
    encode,
    ffmpeg,
    frames_of,
    link,
    output_file,
    probe,
    run,
    staged,
)
from fast_mcp_gears.tools import output as _output
from fast_mcp_gears.tools import source as _source
from fast_mcp_gears.tools.inspect import _capability, graph_file

Source = Annotated[str, Field(description=SOURCE_DOC)]
Output = Annotated[str, Field(description=OUTPUT_DOC)]
Seconds = Annotated[float, Field(ge=0)]

PatternName = Literal["testsrc2", "smptebars", "mandelbrot", "life", "sierpinski", "gradients"]

H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
EVEN = "pad=ceil(iw/2)*2:ceil(ih/2)*2"  # yuv420p needs even sizes


def _span(start: float, end: float | None) -> list[str]:
    if end is not None and end <= start:
        raise ToolError("end must be greater than start.")
    return ["-t", f"{end - start:.3f}"] if end is not None else []


async def trim_video(
    ctx: Context,
    source: Source,
    output: Output,
    start: Seconds = 0,
    end: Annotated[float | None, Field(gt=0, description="Default: end of the source")] = None,
    accurate: Annotated[
        bool,
        Field(
            description="Re-encode for a frame-exact cut; default copies streams and cuts on "
            "keyframes"
        ),
    ] = False,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Cut [start, end) seconds out of a video. Fast stream copy by
    default (starts at the keyframe before `start`); `accurate=true`
    re-encodes (H.264/AAC) for an exact cut.
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    codec = (
        [*H264, "-c:a", "aac"] if accurate else ["-c", "copy", "-avoid_negative_ts", "make_zero"]
    )
    args = ["-ss", f"{start:.3f}", *opts, "-i", src, *_span(start, end), *codec]
    return await ffmpeg(ctx, "trim_video", args, out, start=start, total=end and end - start)


async def video_to_gif(
    ctx: Context,
    source: Source,
    output: Output,
    start: Seconds = 0,
    end: Annotated[float | None, Field(gt=0)] = None,
    fps: Annotated[int, Field(ge=1, le=30)] = 12,
    width: Annotated[int, Field(ge=16, le=1920)] = 480,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Make an animated GIF (looping, palette-optimised) from part of a
    video.
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"
    args = [
        "-ss",
        f"{start:.3f}",
        *opts,
        "-i",
        src,
        *_span(start, end),
        "-vf",
        vf,
        "-loop",
        "0",
        "-f",
        "gif",
    ]
    return await ffmpeg(ctx, "video_to_gif", args, out, start=start, total=end and end - start)


async def generate_test_video(
    ctx: Context,
    output: Output,
    pattern: PatternName = "testsrc2",
    duration: Annotated[float, Field(gt=0, le=600)] = 5,
    width: Annotated[int, Field(ge=16, le=3840, multiple_of=2)] = 1280,
    height: Annotated[int, Field(ge=16, le=2160, multiple_of=2)] = 720,
    fps: Annotated[int, Field(ge=1, le=120)] = 30,
    with_audio: Annotated[bool, Field(description="Add a 440 Hz sine tone")] = False,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Generate a synthetic H.264 test video from an FFmpeg pattern,
    optionally with a tone.
    """
    out = _output(output, overwrite)
    args = ["-f", "lavfi", "-i", f"{pattern}=size={width}x{height}:rate={fps}"]
    if with_audio:
        args += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-c:a", "aac"]
    args += ["-t", f"{duration:.3f}", *H264]
    return await ffmpeg(ctx, "generate_test_video", args, out, total=duration)


AUDIO_CODECS = {
    "copy": "copy",
    "aac": "aac",
    "mp3": "libmp3lame",
    "opus": "libopus",
    "flac": "flac",
    "wav": "pcm_s16le",
}


async def extract_audio(
    ctx: Context,
    source: Source,
    output: Annotated[
        str,
        Field(
            description=f"{OUTPUT_DOC} The extension picks the container (.m4a, .mp3, .opus, "
            ".flac, .wav, .mka)."
        ),
    ],
    codec: Literal["copy", "aac", "mp3", "opus", "flac", "wav"] = "copy",
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Extract the audio track of a video. `copy` keeps the original
    audio without re-encoding (the container must support its codec,
    e.g. AAC in .m4a/.mka).
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    args = [*opts, "-i", src, "-vn", "-sn", "-dn", "-c:a", AUDIO_CODECS[codec]]
    return await ffmpeg(ctx, "extract_audio", args, out)


async def replace_audio(
    ctx: Context,
    video: Source,
    audio: Annotated[
        str, Field(description="Audio source (file or URL); its first audio track is used")
    ],
    output: Output,
    offset_sec: Annotated[
        float, Field(ge=-3600, le=3600, description="Delay (+) or advance (-) the audio")
    ] = 0,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Replace a video's audio with another track. Video is copied as
    is; audio is encoded to AAC; the result ends with the shorter input.
    """
    v_src, v_opts = await asyncio.to_thread(_source, video)
    a_src, a_opts = await asyncio.to_thread(_source, audio)
    out = _output(output, overwrite)
    shift = ["-itsoffset", f"{offset_sec:.3f}"] if offset_sec else []
    args = [
        *v_opts,
        "-i",
        v_src,
        *shift,
        *a_opts,
        "-i",
        a_src,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
    ]
    return await ffmpeg(ctx, "replace_audio", args, out)


_SEQ = re.compile(r"%0?\d*d")


async def images_to_video(
    ctx: Context,
    pattern: Annotated[
        str,
        Field(
            description=(
                "Images under the readable roots: a numbered sequence (frames/img_%03d.png), a "
                "glob (frames/*.jpg, not on Windows) or one image (cover.png, shown for "
                "`duration` seconds)."
            )
        ),
    ],
    output: Output,
    fps: Annotated[float, Field(gt=0, le=120)] = 25,
    duration: Annotated[float, Field(gt=0, le=3600, description="Only for a single image")] = 5,
    filters: list[safety.FilterOp] | None = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Turn an image sequence, or a single still, into an H.264 video.
    Optional typed `filters` (scale, crop, text, ...) apply to every
    frame.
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
    glob = any(c in name for c in "*?[")
    if glob or _SEQ.search(name):
        if glob and os.name == "nt":
            raise ToolError(
                "Glob patterns need FFmpeg's glob support, which Windows builds lack; use %03d."
            )
        # every file the pattern can name is checked: a symlinked frame
        # could point outside the roots
        matches = [m.resolve() for m in folder.glob(_SEQ.sub("*", name))]
        if not matches:
            raise ToolError(f"No files match {pattern!r}.")
        if not all(any(m.is_relative_to(r) for r in cfg.roots) for m in matches):
            raise ToolError(f"Some files matching {pattern!r} link outside the readable roots.")
        inp = [*(["-pattern_type", "glob"] if glob else []), *rate, "-i", str(folder / name)]
    else:
        image, _ = safety.check_source(str(folder / name), cfg.roots)
        inp = ["-loop", "1", *rate, "-i", image, "-t", f"{duration:.3f}"]
    out = _output(output, overwrite)
    vf = ",".join(filter(None, [safety.compile_filters(filters or []), EVEN]))
    # -f image2 before -i: only image files are read, never a playlist
    # that points elsewhere.
    args = ["-f", "image2", "-protocol_whitelist", "file", *inp, "-vf", vf, *H264]
    return await ffmpeg(ctx, "images_to_video", args, out)


# ------------------------------------------------------------ transcode

Preset = Literal[
    "ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"
]


def _encoder(
    codec: str, hw: str, crf: int | None, bitrate: str | None, preset: str | None
) -> tuple[list[str], list[str], list[str]]:
    if preset and not (codec in ("h264", "hevc") and hw == "none"):
        raise ToolError("preset only applies to h264 and hevc with hw=none.")
    if reason := encoders.problem(settings().ffmpeg, hw, codec):
        hint = "video_encoders in system_info lists what works"
        raise ToolError(
            f"Cannot encode {codec} with hw={hw}: {reason}. Use hw=none (CPU) or another codec; "
            f"{hint}."
        )
    return encoders.options(codec, hw, crf, bitrate, preset)


def _tempo(speed: float, total: float | None) -> str:
    """Filters that change the speed of the sound, `total` seconds long
    afterwards, and not its pitch. The last 12 ms can be missing, but
    padding the sound against that hangs FFmpeg 8.0.
    """
    steps = [0.5, speed / 0.5] if speed < 0.5 else [speed]  # atempo takes 0.5 or more
    return ",".join(
        [
            # a sound that starts late: atempo would not move its start
            "aresample=48000:first_pts=0",
            # atempo slows down around the middle of its window of 2048
            # samples, which makes the sound early
            *([f"adelay={1024 / 48 * (1 - speed):.2f}:all=1"] if speed < 1 else []),
            *(f"atempo={s:g}" for s in steps),
            *([f"atrim=end={total:.6f}"] if total else []),
        ]
    )


async def transcode_video(
    ctx: Context,
    source: Source,
    output: Annotated[
        str,
        Field(description=f"{OUTPUT_DOC} The extension picks the container (.mp4, .mkv, .webm)."),
    ],
    video_codec: Annotated[
        Literal["h264", "hevc", "av1", "vp9", "copy"],
        Field(description="copy = change only the container or audio"),
    ] = "h264",
    crf: Annotated[
        int | None,
        Field(
            ge=0,
            le=63,
            description="Quality, lower is better; default suits the codec. Not with bitrate",
        ),
    ] = None,
    bitrate: Annotated[
        str | None, Field(pattern=r"^\d+(\.\d+)?[kM]$", description="Such as 2500k or 4M")
    ] = None,
    preset: Annotated[
        Preset | None, Field(description="h264/hevc speed against size; default veryfast")
    ] = None,
    filters: Annotated[
        list[safety.FilterOp] | None, Field(description="Applied to the video in order")
    ] = None,
    speed: Annotated[
        float,
        Field(
            ge=0.25,
            le=4,
            description="2 = twice as fast, 0.5 = half as fast; the sound follows and keeps its "
            "pitch. Times in `filters` stay those of the source",
        ),
    ] = 1,
    audio: Annotated[
        Literal["copy", "aac", "opus", "drop"], Field(description=".webm needs opus")
    ] = "aac",
    hw: Annotated[
        Literal["none", "nvenc", "vaapi", "qsv"],
        Field(
            description="Hardware encoder; video_encoders in system_info says which ones work here"
        ),
    ] = "none",
    stream_index: Annotated[
        int, Field(ge=0, description="Which video stream, if there are several")
    ] = 0,
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Convert a video: codec, quality or bitrate, container, audio,
    `speed` (faster or slower), and typed `filters` (scale, crop, fps,
    deinterlace, text, ...). Reports progress; a long run returns a
    session_id.
    """
    if crf is not None and bitrate:
        raise ToolError("Pass crf or bitrate, not both.")
    ops = filters or []
    if audio != "drop" and any(op.op == "trim" for op in ops):
        raise ToolError(
            "The trim filter leaves audio untrimmed: use trim_video first, or audio=drop."
        )
    if speed != 1 and "copy" in (video_codec, audio):
        raise ToolError("speed needs re-encoding: it cannot be combined with a codec of copy.")
    src, opts = await asyncio.to_thread(_source, source)
    chain, tempo, total = [safety.compile_filters(ops)], [], None
    if speed != 1:
        meta = await asyncio.to_thread(probe, src, opts, stream_index)
        total = _duration(meta) / speed or None
        fps = [op.fps for op in ops if op.op == "fps"] or [meta.get("source_video_framerate")]
        chain.append(f"setpts=PTS/{speed:g},fps={fps[-1] or 25:g}:start_time=0")
        if audio != "drop" and meta.get("source_has_audio"):
            tempo = ["-af", _tempo(speed, total)]
    if video_codec == "copy":
        if ops or crf is not None or bitrate or preset or hw != "none":
            raise ToolError(
                "video_codec=copy cannot be combined with filters, crf, bitrate, preset or hw."
            )
        pre, video = [], ["-c:v", "copy"]
    else:
        pre, extra, video = await asyncio.to_thread(
            _encoder, video_codec, hw, crf, bitrate, preset
        )
        video = [
            "-vf",
            ",".join(filter(None, [*chain, EVEN, *extra])),
            *video,
        ]
    out = _output(output, overwrite)
    sound = ["-an"] if audio == "drop" else ["-map", "0:a?", *tempo, "-c:a", AUDIO_CODECS[audio]]
    args = [*pre, *opts, "-i", src, "-map", f"0:V:{stream_index}", *video, *sound]
    return await ffmpeg(ctx, "transcode_video", args, out, total=total, background=background)


# ------------------------------------------------------------ stabilize


def _stabilize(
    job: jobs.Job,
    src: str,
    opts: list[str],
    out: Path,
    stab: dict[str, Any],
    crop_n_zoom: bool,
    border: int | None,
) -> tuple[OutputFile, list]:
    with decoder(src, opts) as gear, staged(out) as tmp:
        fps, meta = gear.framerate or 25.0, gear.metadata
        short = min(display_size(meta))
        if border is None:
            border = max(1, round(short * 0.05)) if crop_n_zoom else 0
        if crop_n_zoom and 2 * border >= short:
            raise ToolError(f"border_size {border} leaves nothing of a {short} px side.")
        stabilizer = Stabilizer(**stab, border_size=border, crop_n_zoom=crop_n_zoom)
        params: dict[str, Any] = {}
        if meta.get("source_has_audio"):
            # Keys before `-i` are options of the audio input. ASW never
            # emits frame 0, so its audio starts one frame later too.
            if stab["mode"] is StabilizerMode.ASW:
                params["-ss"] = f"{1 / fps:.6f}"
            params |= {
                **dict(zip(opts[::2], opts[1::2], strict=True)),
                "-i": src,
                "-acodec": "aac",
            }
        params |= {
            "-input_framerate": fps,
            "-vcodec": "libx264",
            "-preset": "veryfast",
            "-crf": "20",
        }

        def stabilized() -> Iterator[np.ndarray]:
            for n, frame in enumerate(frames_of(gear), 1):
                job.check()
                job.report(n / fps, float(meta.get("source_duration_sec") or 0))
                if (steady := stabilizer.stabilize(frame)) is not None:
                    yield steady
            job.check()
            yield from stabilizer.flush()

        encode(str(tmp), stabilized(), params)
    f = output_file(out)
    return f, [link(f)]


def _vidstab(job: jobs.Job, src: str, opts: list[str], out: Path, detect: str, transform: str):
    """vid.stab's two passes: measure the shake of the whole clip into a
    .trf file, then correct it.
    """
    video = [*opts, "-i", src, "-map", "0:V:0", "-vf"]
    planar = f"{EVEN},format=yuv420p"  # packed RGB can crash vid.stab
    with tempfile.TemporaryDirectory(prefix="fmm-vidstab-", ignore_cleanup_errors=True) as folder:
        trf = safety.escape_filter_value(
            str(Path(folder) / "shake.trf")
        )  # drive letters and \ on Windows
        run(
            [*video, f"{planar},vidstabdetect={detect}:result={trf}", "-f", "null", "-"],
            lambda done, total: job.report(done, 2 * total),
            job.cancel,
        )
        job.check()
        with staged(out) as tmp:
            run(
                [
                    *video,
                    f"{planar},vidstabtransform={transform}:input={trf}",
                    "-map",
                    "0:a?",
                    *H264,
                    "-c:a",
                    "aac",
                    "-y",
                    str(tmp),
                ],
                lambda done, total: job.report(total + done, 2 * total),
                job.cancel,
            )
            job.check()
    f = output_file(out)
    return f, [link(f)]


async def stabilize_video(
    ctx: Context,
    source: Source,
    output: Output,
    mode: Annotated[
        Literal["asw", "kalman", "vidstab"],
        Field(
            description="asw = smoothest, looks ahead; kalman = reacts at once, better for fast "
            "pans; vidstab = FFmpeg's vid.stab, measures the whole clip first (files only, "
            "needs libvidstab)",
        ),
    ] = "asw",
    smoothing_radius: Annotated[
        int, Field(ge=3, le=120, description="asw and vidstab: frames to average over")
    ] = 25,
    process_noise: Annotated[
        float, Field(gt=0, le=10, description="kalman: higher follows motion faster")
    ] = 4e-3,
    measurement_noise: Annotated[
        float, Field(gt=0, le=100, description="kalman: higher smooths more")
    ] = 0.25,
    shakiness: Annotated[
        int, Field(ge=1, le=10, description="vidstab: how shaky the video is, 10 = very")
    ] = 5,
    crop_n_zoom: Annotated[
        bool, Field(description="Hide the moving black edges by zooming in")
    ] = False,
    border_size: Annotated[
        int | None,
        Field(
            ge=0,
            le=1000,
            description="asw and kalman: pixels to crop (crop_n_zoom, default 5%) or to add "
            "around the frame",
        ),
    ] = None,
    border_type: Annotated[
        Literal["black", "reflect", "reflect_101", "replicate", "wrap"],
        Field(description="What fills the edges without crop_n_zoom; vidstab: black only"),
    ] = "black",
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Remove camera shake (H.264/AAC output, audio kept in sync).
    Slower than the other edit tools: try it on a few seconds cut with
    trim_video first.
    """
    src, opts = await asyncio.to_thread(_source, source)
    out = _output(output, overwrite)
    if mode == "vidstab":
        if "://" in src:
            raise ToolError(
                "mode=vidstab reads the video twice, so it needs a file; use asw or kalman for "
                "a URL."
            )
        if border_size is not None or border_type != "black":
            raise ToolError("mode=vidstab takes no border_size, and only border_type=black.")
        if not {"vidstabdetect", "vidstabtransform"}.issubset(
            await asyncio.to_thread(_capability, settings().ffmpeg, "filters")
        ):
            raise ToolError(
                "This FFmpeg has no vidstabdetect/vidstabtransform filters (built without "
                "libvidstab); use mode=asw or kalman."
            )
        detect = f"shakiness={shakiness}"
        # vid.stab averages over 2*smoothing+1 frames
        transform = f"smoothing={smoothing_radius // 2}:" + (
            "optzoom=1" if crop_n_zoom else "optzoom=0:crop=black"
        )
        return await jobs.run(
            ctx,
            "stabilize_video",
            lambda job: _vidstab(job, src, opts, out, detect, transform),
            background,
        )
    if mode == "asw":
        stab = {"mode": StabilizerMode.ASW, "smoothing_radius": smoothing_radius}
    else:
        stab = {
            "mode": StabilizerMode.KALMAN,
            "process_noise": process_noise,
            "measurement_noise": measurement_noise,
        }
    stab["border_type"] = border_type

    def work(job: jobs.Job):
        return _stabilize(job, src, opts, out, stab, crop_n_zoom, border_size)

    return await jobs.run(ctx, "stabilize_video", work, background)


# ------------------------------------------------------ remove silence

# From the filter itself, not from a title in the file. Times can be
# such as 2.08333e-05.
_SILENCE = re.compile(r"silencedetect\w* @ [^\n]*\bsilence_(start|end): (-?[\d.]+(?:e-?\d+)?)")


def _loud_parts(log: str, fps: float, frames: int, keep_sec: float) -> list[tuple[int, int]]:
    """What stays, as [first, end) frames: everything outside of the
    silences in FFmpeg's log, plus `keep_sec` at both sides of a cut.
    """
    edges = [(m[1], float(m[2]) * fps) for m in _SILENCE.finditer(log)]
    if edges and edges[-1][0] == "start":
        edges.append(("end", frames))  # some versions do not say that the file ends silent
    keep, parts, at = keep_sec * fps, [], 0
    for (_, start), (_, end) in zip(edges[::2], edges[1::2], strict=True):
        # nothing to keep before the first sound and after the last one
        first = 0 if start < 1 else round(start + keep)
        last = frames if end > frames - 1 else round(end - keep)
        if last > first:
            parts.append((at, first))
            at = last
    return [(a, b) for a, b in [*parts, (at, frames)] if b > a]


def _within(parts: list[tuple[int, int]]) -> str:
    """Expression that is true for the frames in `parts`. A binary
    search: FFmpeg 7.1 refuses a sum of more than about 100 terms.
    """
    if len(parts) == 1:
        return f"between(n,{parts[0][0]},{parts[0][1] - 1})"
    half = len(parts) // 2
    return f"if(lt(n,{parts[half][0]}),{_within(parts[:half])},{_within(parts[half:])})"


def _remove_silence(
    job: jobs.Job,
    src: str,
    opts: list[str],
    out: Path,
    meta: dict[str, Any],
    detect: str,
    keep_sec: float,
):
    """Find the silences, then cut them out of picture and sound at the
    same frames.
    """
    fps = float(meta.get("source_video_framerate") or 25)
    frames = max(1, round(_duration(meta) * fps))
    length = frames / fps
    # from the first to the last frame, silent where there is no sound
    whole = f"aresample=48000:async=1:first_pts=0,apad=whole_dur={length:.6f}"
    log = run(
        [*opts, "-i", src, "-map", "0:a:0", "-af", f"{whole},{detect}", "-f", "null", "-"],
        lambda done, _: job.report(done, 2 * length),
        job.cancel,
        log_lines=1_000_000,
    )
    job.check()
    parts = _loud_parts(log, fps, frames, keep_sec)
    if not parts:
        raise ToolError(f"The whole sound counts as silence ({detect}); lower threshold_db.")
    if parts == [(0, frames)]:
        raise ToolError(
            f"No silence found ({detect}). Raise threshold_db for a noisy recording, or lower "
            "min_silence_sec."
        )
    # select for the picture, atrim for the sound: aselect cuts between
    # blocks of samples, and the sound drifts away from the picture
    n = range(len(parts))
    graph = [
        f"[0:V:0]fps={fps:g}:start_time=0,tpad=stop=-1:stop_mode=clone,trim=end_frame={frames},"
        f"select='{_within(parts)}',setpts=N/{fps:g}/TB,fps={fps:g},{EVEN}[v]",
        f"[0:a:0]{whole},asplit={len(parts)}" + "".join(f"[s{i}]" for i in n),
        *(
            f"[s{i}]atrim={a / fps:.6f}:{b / fps:.6f},asetpts=PTS-STARTPTS[a{i}]"
            for i, (a, b) in enumerate(parts)
        ),
        "".join(f"[a{i}]" for i in n) + f"concat=n={len(parts)}:v=0:a=1[a]",
    ]
    kept = sum(b - a for a, b in parts) / fps
    with tempfile.TemporaryDirectory(prefix="fmm-silence-", ignore_cleanup_errors=True) as folder:
        # a file: hundreds of cuts are too long for a Windows command
        script = Path(folder) / "graph.txt"
        script.write_text(";".join(graph))
        args = [*opts, "-i", src, graph_file(settings().ffmpeg), str(script)]
        with staged(out) as tmp:
            run(
                [*args, "-map", "[v]", "-map", "[a]", *H264, "-c:a", "aac", "-y", str(tmp)],
                lambda done, _: job.report(length * (1 + done / kept), 2 * length),
                job.cancel,
            )
            job.check()
    f = output_file(out)
    return f, [link(f)]


async def remove_silence(
    ctx: Context,
    source: Annotated[str, Field(description="A video file with sound, under the readable roots")],
    output: Output,
    threshold_db: Annotated[
        float,
        Field(
            ge=-90,
            le=-5,
            description="Sound below this is silence; raise it, such as to -25, for a noisy "
            "recording",
        ),
    ] = -30,
    min_silence_sec: Annotated[
        float, Field(ge=0.1, le=60, description="Shorter pauses stay")
    ] = 0.5,
    keep_sec: Annotated[
        float,
        Field(ge=0, le=5, description="Silence left at each side of a cut, so no word is clipped"),
    ] = 0.1,
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Find the silent parts of a video and cut them out, picture and
    sound together (jump cuts). H.264/AAC output.
    """
    if 2 * keep_sec >= min_silence_sec:
        raise ToolError("keep_sec must be less than half of min_silence_sec.")
    if "://" in source:
        raise ToolError(
            "remove_silence reads the video twice, so it needs a file; save the URL with "
            "transcode_video first."
        )
    src, opts = await asyncio.to_thread(_source, source)
    meta = await asyncio.to_thread(probe, src, opts)
    for kind, stream in (("video", "video stream"), ("audio", "sound")):
        if not meta.get(f"source_has_{kind}"):
            raise ToolError(f"{source!r} has no {stream}.")
    if not _duration(meta):
        raise ToolError(
            f"{source!r} does not say how long it is; run transcode_video on it first."
        )
    out = _output(output, overwrite)
    detect = f"silencedetect=noise={threshold_db:g}dB:duration={min_silence_sec:g}"

    def work(job: jobs.Job):
        return _remove_silence(job, src, opts, out, meta, detect, keep_sec)

    return await jobs.run(ctx, "remove_silence", work, background)


# ------------------------------------------------ compose and watermark


def _duration(meta: dict[str, Any]) -> float:
    return float(meta.get("source_duration_sec") or 0)


async def compose_videos(
    ctx: Context,
    sources: Annotated[list[Source], Field(min_length=2, max_length=16)],
    output: Output,
    layout: Annotated[
        Literal["side_by_side", "stack", "grid", "pip", "cut", "crossfade"],
        Field(
            description="pip = the second video small over the first; cut = one after the other, "
            "joined exactly; crossfade = the same, blended into each other"
        ),
    ],
    width: Annotated[
        int | None,
        Field(
            ge=16,
            le=3840,
            multiple_of=2,
            description="Size of each cell; default from the first video",
        ),
    ] = None,
    height: Annotated[int | None, Field(ge=16, le=2160, multiple_of=2)] = None,
    position: Annotated[safety.Position, Field(description="pip only")] = "bottom_right",
    margin: Annotated[safety.Margin, Field(description="pip only: pixels from the edge")] = 16,
    scale: Annotated[
        float, Field(gt=0, le=1, description="pip only: width relative to the first video")
    ] = 0.3,
    fade_sec: Annotated[float, Field(gt=0, le=10, description="crossfade only")] = 1.0,
    audio_from: Annotated[
        int | None,
        Field(
            ge=0,
            description="Index of the source whose audio is kept, null for silence. cut and "
            "crossfade keep the sound of all",
        ),
    ] = 0,
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Combine videos into one: side by side, stacked, in a grid,
    picture-in-picture, or one after the other with hard cuts or
    crossfades. Every video is fitted into the same cell size
    (letterboxed) at the first one's frame rate; shorter videos hold
    their last frame.
    """
    if layout == "pip" and len(sources) != 2:
        raise ToolError("pip takes exactly two sources.")
    if audio_from is not None and audio_from >= len(sources):
        raise ToolError(f"audio_from must be below {len(sources)}.")
    checked = await asyncio.gather(*(asyncio.to_thread(_source, s) for s in sources))
    metas = await asyncio.gather(*(asyncio.to_thread(probe, *c) for c in checked))
    for name, m in zip(sources, metas, strict=True):
        if not m.get("source_has_video"):
            raise ToolError(f"{name!r} has no video stream.")
    out = _output(output, overwrite)

    w0, h0 = display_size(metas[0])
    w = width or (round(height * w0 / h0 / 2) * 2 if height else w0 + w0 % 2)
    h = height or round(w * h0 / w0 / 2) * 2
    fps = float(metas[0].get("source_video_framerate") or 25)
    durations = [_duration(m) for m in metas]
    total = max(durations)
    n = len(sources)

    def fitted(i: int, cw: int, ch: int, hold: str = "") -> str:
        return (
            f"[{i}:V:0]scale={cw}:{ch}:force_original_aspect_ratio=decrease,pad={cw}:{ch}:-1:-1,setsar=1,"
            f"fps={fps:g}{hold},settb=AVTB,format=yuv420p[v{i}]"
        )

    cells = "".join(f"[v{i}]" for i in range(n))
    sound = []
    if (
        layout not in ("cut", "crossfade")
        and audio_from is not None
        and metas[audio_from].get("source_has_audio")
    ):
        sound = ["-map", f"{audio_from}:a:0", "-c:a", "aac"]
    if layout == "pip":
        pw = max(2, round(w * scale / 2) * 2)
        wi, hi = display_size(metas[1])
        graph = [fitted(0, w, h), fitted(1, pw, max(2, round(pw * hi / wi / 2) * 2))]
        graph.append(f"{cells}overlay={safety.place(position, margin)}[v]")
    elif layout in ("cut", "crossfade"):
        shortest = fade_sec if layout == "crossfade" else 0
        if min(durations) <= shortest:
            raise ToolError(f"Every video must have a known duration longer than {shortest:g}s.")
        # A clip's picture can start late or end before its sound: fill
        # its whole length
        hold = ":start_time=0,tpad=stop=-1:stop_mode=clone,trim="
        if layout == "cut":
            # whole frames, for the sound too, so that it stays with the
            # picture after any number of clips
            frames = [max(1, round(d * fps)) for d in durations]
            durations = [count / fps for count in frames]
            graph = [fitted(i, w, h, f"{hold}end_frame={c}") for i, c in enumerate(frames)]
            # without fps last, FFmpeg 7.1 drops the final frame
            graph.append(f"{cells}concat=n={n},setpts=N/{fps:g}/TB,fps={fps:g}[v]")
            total = sum(durations)
        else:
            # xfade loses the next clip if the picture ends before the
            # fade starts: two frames more if another clip follows
            graph = [
                fitted(i, w, h, f"{hold}duration={d + (2 / fps if i < n - 1 else 0):.3f}")
                for i, d in enumerate(durations)
            ]
            last, at = "v0", 0.0
            for i in range(1, n):
                at += durations[i - 1] - fade_sec
                name = "v" if i == n - 1 else f"x{i}"
                graph.append(
                    f"[{last}][v{i}]xfade=transition=fade:duration={fade_sec:g}:offset={at:.3f}"
                    f"[{name}]"
                )
                last = name
            total = at + durations[-1]
        has_sound = [m.get("source_has_audio") for m in metas]
        if audio_from is not None and any(has_sound):
            # each clip's sound starts at 0 and has a fixed length, so
            # audio cuts stay on the video cuts
            for i, d in enumerate(durations):
                own = f"[{i}:a:0]aresample=48000:first_pts=0,aformat=channel_layouts=stereo,apad,"
                none = "aevalsrc=0:channel_layout=stereo:sample_rate=48000,"
                graph.append(f"{own if has_sound[i] else none}atrim=0:{d:.6f}[a{i}]")
            if layout == "cut":
                graph.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]")
            else:
                last = "a0"
                for i in range(1, n):
                    name = "a" if i == n - 1 else f"y{i}"
                    graph.append(f"[{last}][a{i}]acrossfade=d={fade_sec:g}[{name}]")
                    last = name
            sound = ["-map", "[a]", "-c:a", "aac"]
    else:
        cols = {"side_by_side": n, "stack": 1}.get(layout) or int(np.ceil(np.sqrt(n)))
        places = "|".join(f"{i % cols * w}_{i // cols * h}" for i in range(n))
        graph = [fitted(i, w, h) for i in range(n)]
        graph.append(f"{cells}xstack=inputs={n}:layout={places}:fill=black[v]")
        if cols * w > 8192 or -(-n // cols) * h > 8192:
            raise ToolError(f"{n} cells of {w}x{h} are too large together; pass a smaller width.")
    inputs = [arg for src, opts in checked for arg in (*opts, "-i", src)]
    args = [*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", *sound, *H264]
    return await ffmpeg(
        ctx, "compose_videos", args, out, total=total or None, background=background
    )


async def add_watermark(
    ctx: Context,
    source: Source,
    image: Annotated[
        str, Field(description="Logo image under the readable roots; transparency is kept")
    ],
    output: Output,
    position: safety.Position = "bottom_right",
    scale: Annotated[
        float, Field(gt=0, le=1, description="Logo width relative to the video's")
    ] = 0.15,
    opacity: Annotated[float, Field(gt=0, le=1)] = 0.8,
    margin: safety.Margin = 16,
    overwrite: bool = False,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Put a logo over a whole video. Audio is copied."""
    src, opts = await asyncio.to_thread(_source, source)
    if "://" in image:
        raise ToolError("image must be a file under the readable roots.")
    logo, logo_opts = await asyncio.to_thread(_source, image)
    meta = await asyncio.to_thread(probe, src, opts)
    if not meta.get("source_has_video"):
        raise ToolError(f"{source!r} has no video stream.")
    out = _output(output, overwrite)
    logo_w = max(1, round(display_size(meta)[0] * scale))
    graph = (
        f"[1:v]scale={logo_w}:-1,format=rgba,colorchannelmixer=aa={opacity:g}[logo];"
        f"[0:V:0][logo]overlay={safety.place(position, margin)},{EVEN}[v]"
    )
    args = [
        *opts,
        "-i",
        src,
        "-f",
        "image2",
        "-pattern_type",
        "none",
        *logo_opts,
        "-i",
        logo,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "0:a?",
        "-c:a",
        "copy",
        *H264,
    ]
    return await ffmpeg(ctx, "add_watermark", args, out, background=background)


# ----------------------------------------------------------- DASH / HLS


class Rendition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution: str = Field(pattern=r"^[1-9]\d{1,3}x[1-9]\d{1,3}$", description="Such as 1280x720")
    video_bitrate: str = Field(pattern=r"^\d+(\.\d+)?[kM]$", description="Such as 3M or 800k")


class StreamPackage(BaseModel):
    manifest: OutputFile
    directory: str = Field(
        description="Absolute path; serve this whole folder over HTTP to play the stream"
    )
    files: int
    size_bytes: int
    variants: list[str] = Field(description="Resolutions, the source's own first")


def _package(
    job: jobs.Job, src: str, folder: Path, fmt: str, ladder: list[Rendition], segment_type: str
) -> tuple[StreamPackage, list]:
    name = "manifest.mpd" if fmt == "dash" else "master.m3u8"
    params: dict[str, Any] = {"-video_source": src, "-progress_callback": job.report}
    if ladder:
        params["-streams"] = [
            {"-resolution": r.resolution, "-video_bitrate": r.video_bitrate} for r in ladder
        ]
    if fmt == "hls":
        params["-hls_segment_type"] = segment_type
    size = display_size(probe(src, []))
    tmp = folder.with_name(f".{secrets.token_hex(4)}.{folder.name}")
    tmp.mkdir()
    try:
        gear = StreamGear(
            str(tmp / name), format=fmt, custom_ffmpeg=settings().ffmpeg, logging=False, **params
        )
        job.on_stop = gear.close
        job.check()
        gear.transcode_source()  # returns without raising when closed
        job.check()
        tmp.rename(folder)
    except subprocess.CalledProcessError as e:
        raise ToolError(
            f"Packaging failed (exit {e.returncode}): {(e.stderr or '')[-1500:]}"
        ) from None
    except (RuntimeError, ValueError) as e:
        raise ToolError(f"Packaging failed: {e}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    files = [f for f in folder.iterdir() if f.is_file()]
    manifest = output_file(folder / name)
    data = StreamPackage(
        manifest=manifest,
        directory=str(folder),
        files=len(files),
        size_bytes=sum(f.stat().st_size for f in files),
        variants=["{}x{}".format(*size), *(r.resolution for r in ladder)],
    )
    return data, [link(manifest)]


async def package_adaptive_stream(
    ctx: Context,
    source: Annotated[str, Field(description="A video file under the readable roots (no URLs)")],
    output_dir: Annotated[
        str,
        Field(
            description="New folder for the manifest and segments, relative to the output "
            "directory"
        ),
    ],
    format: Literal["dash", "hls"] = "hls",
    ladder: Annotated[
        list[Rendition] | None,
        Field(
            max_length=8,
            description="Extra renditions; the source's own resolution is always included",
        ),
    ] = None,
    segment_type: Annotated[Literal["mpegts", "fmp4"], Field(description="hls only")] = "mpegts",
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[StreamPackage]]:
    """Package a video file for adaptive streaming: a DASH or HLS
    manifest plus H.264/AAC segments, in one or more resolutions
    (`ladder`).
    """
    if "://" in source:
        # StreamGear has no way to put FFmpeg's protocol whitelist
        # before its input.
        raise ToolError("Only files can be packaged; save the URL with transcode_video first.")
    src, _ = await asyncio.to_thread(_source, source)
    folder = _output(output_dir, False)

    def work(job: jobs.Job):
        return _package(job, src, folder, format, ladder or [], segment_type)

    return await jobs.run(ctx, "package_adaptive_stream", work, background)


TOOLS = [
    (trim_video, WRITES_OPEN),
    (video_to_gif, WRITES_OPEN),
    (generate_test_video, WRITES),
    (extract_audio, WRITES_OPEN),
    (replace_audio, WRITES_OPEN),
    (images_to_video, WRITES),
    (transcode_video, WRITES_OPEN),
    (stabilize_video, WRITES_OPEN),
    (remove_silence, WRITES),
    (compose_videos, WRITES_OPEN),
    (add_watermark, WRITES_OPEN),
    (package_adaptive_stream, WRITES),
]
