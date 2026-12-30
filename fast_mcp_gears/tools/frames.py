"""Frames: seeing and analysing video (group `frames`)."""

from __future__ import annotations

import asyncio
import bisect
import itertools
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Literal

import cv2
import numpy as np
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import BaseModel, Field
from vidgear.gears import CamGear, FFGear, ScreenGear

from fast_mcp_gears import jobs, media
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import (
    OUTPUT_DOC,
    READ_ONLY,
    READ_ONLY_OPEN,
    READ_TIMEOUT,
    SOURCE_DOC,
    Background,
    OutputFile,
    decoder,
    frames_of,
    link,
    output,
    output_file,
    probe,
    result,
)
from fast_mcp_gears.tools import source as _source  # tools below have a parameter named `source`
from fast_mcp_gears.tools.inspect import only_capture, screengear_monitor

MAX_FRAMES = 64
MAX_IMAGES = 16

MaxDim = Annotated[
    int, Field(ge=64, le=2048, description="Longest side of the returned image, in pixels")
]


def _grab(src: str, opts: list[str], at: float) -> np.ndarray:
    """One BGR frame at `at` seconds (input seeking: fast, lands on the
    exact frame).
    """
    prefixes = [*opts, "-ss", f"{at:.3f}"] if at > 0 else opts
    try:
        gear = FFGear(
            source=src,
            frame_format="bgr24",
            custom_ffmpeg=settings().ffmpeg,
            **{"-ffprefixes": prefixes},
        )
    except (RuntimeError, ValueError) as e:
        hint = f" at {at:g}s (past the end?)" if at > 0 else ""
        raise ToolError(f"Cannot read a frame{hint}: {e}") from None
    try:
        frame = gear.start().read(timeout=READ_TIMEOUT)
    except TimeoutError:
        raise ToolError(f"No frame within {READ_TIMEOUT:g}s at {at:g}s.") from None
    finally:
        gear.stop()
    if frame is None:
        raise ToolError(f"No frame at {at:g}s (past the end of the source?).")
    return frame


def _save(frame: np.ndarray, path: Path) -> OutputFile:
    if not cv2.imwrite(str(path), frame):
        raise ToolError(f"Cannot write {path.name}: use a .jpg, .png or .webp name.")
    return output_file(path)


class FrameResult(BaseModel):
    at_sec: float
    width: int = Field(description="Decoded frame size, before resizing for the model")
    height: int
    saved: OutputFile | None = None


def grab_frame(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    at_sec: Annotated[float, Field(ge=0)] = 0,
    max_dim: MaxDim = 768,
    save_as: Annotated[
        str | None, Field(description=f"Also save at full size. {OUTPUT_DOC}")
    ] = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, FrameResult]:
    """See one frame of a video at `at_sec` seconds, as an image."""
    src, opts = _source(source)
    out = output(save_as, overwrite) if save_as else None
    frame = _grab(src, opts, at_sec)
    saved = _save(frame, out) if out else None
    h, w = frame.shape[:2]
    data = FrameResult(at_sec=at_sec, width=w, height=h, saved=saved)
    return result(data, media.to_image(frame, max_dim).to_image_content())


class FramesResult(BaseModel):
    timestamps: list[float]
    width: int = Field(description="Decoded frame size, before resizing for the model")
    height: int
    files: list[OutputFile] = Field(default_factory=list, description="Only for return_as=files")


def _timestamps(src: str, opts: list[str], every_sec: float | None, count: int) -> list[float]:
    meta = probe(src, opts)
    duration = float(meta.get("source_duration_sec") or 0)
    if duration <= 0:
        raise ToolError("Source has no known duration (live stream?); pass explicit timestamps.")
    if every_sec:
        n = int(duration // every_sec) + 1
        if n > MAX_FRAMES:
            raise ToolError(
                f"every_sec={every_sec:g} gives {n} frames; the limit is {MAX_FRAMES}."
            )
        return [round(i * every_sec, 3) for i in range(n) if i * every_sec < duration]
    return [
        round(duration * (i + 0.5) / count, 3) for i in range(count)
    ]  # cell centres, never the very end


def _deliver(
    frames: list[np.ndarray],
    ts: list[float],
    return_as: str,
    max_dim: int,
    folder: str,
    overwrite: bool,
) -> CallToolResult:
    h, w = frames[0].shape[:2]
    data = FramesResult(timestamps=ts, width=w, height=h)
    if return_as == "files":
        data.files = [
            _save(f, output(f"{folder}/{t:09.3f}.jpg", overwrite))
            for f, t in zip(frames, ts, strict=True)
        ]
        return result(data, *(link(f) for f in data.files))
    if return_as == "images":
        return result(data, *(media.to_image(f, max_dim).to_image_content() for f in frames))
    sheet = media.contact_sheet(frames, [f"{t:.2f}s" for t in ts])
    return result(data, media.to_image(sheet, max_dim).to_image_content())


def extract_frames(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    timestamps: Annotated[
        list[Annotated[float, Field(ge=0)]] | None, Field(max_length=MAX_FRAMES)
    ] = None,
    every_sec: Annotated[float | None, Field(gt=0)] = None,
    count: Annotated[int, Field(ge=1, le=MAX_FRAMES)] = 9,
    return_as: Literal["contact_sheet", "images", "files"] = "contact_sheet",
    max_dim: MaxDim = 1024,
    save_dir: Annotated[
        str | None,
        Field(description="Folder for return_as=files, relative to the output directory"),
    ] = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, FramesResult]:
    """See several moments of a video. Pick frames by explicit
    `timestamps`, one `every_sec` seconds, or `count` evenly spaced
    (default 9). Returned as one labelled contact sheet (default,
    cheapest), separate `images`, or JPEG `files` in the output
    directory (`return_as`).
    """
    src, opts = _source(source)
    ts = sorted(set(timestamps)) if timestamps else _timestamps(src, opts, every_sec, count)
    if return_as == "images" and len(ts) > MAX_IMAGES:
        raise ToolError(
            f"{len(ts)} frames as separate images is too many (max {MAX_IMAGES}); use a contact "
            "sheet."
        )
    # ponytail: one seek + decode per timestamp; a single fps/select
    # pass wins past ~50 frames.
    frames = [_grab(src, opts, t) for t in ts]
    folder = save_dir or f"{Path(source).stem or 'frames'}_frames"
    return _deliver(frames, ts, return_as, max_dim, folder, overwrite)


# --------------------------------------------------- per-frame metadata

_METADATA = {"-extract_metadata": True}


def extract_keyframes(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    start: Annotated[
        float, Field(ge=0, description="Skip to this second, to read on after a previous call")
    ] = 0,
    limit: Annotated[int, Field(ge=1, le=MAX_FRAMES)] = 16,
    return_as: Literal["contact_sheet", "images", "files"] = "contact_sheet",
    max_dim: MaxDim = 1024,
    save_dir: Annotated[
        str | None,
        Field(description="Folder for return_as=files, relative to the output directory"),
    ] = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, FramesResult]:
    """See the first `limit` keyframes after `start`, with their
    timestamps. Very fast, because nothing else is decoded; keyframes
    are also the points where trim_video can cut without re-encoding.
    """
    src, opts = _source(source)
    if return_as == "images" and limit > MAX_IMAGES:
        raise ToolError(
            f"At most {MAX_IMAGES} separate images; lower limit or use a contact sheet."
        )
    frames, ts = [], []
    with decoder(src, ["-skip_frame", "nokey", "-ss", f"{start:.3f}", *opts], **_METADATA) as gear:
        for frame, meta in frames_of(gear):
            frames.append(frame)
            ts.append(round(start + (meta or {}).get("pts_time", 0.0), 3))
            if len(frames) == limit:
                break
    folder = save_dir or f"{Path(source).stem or 'frames'}_keyframes"
    return _deliver(frames, ts, return_as, max_dim, folder, overwrite)


class FrameInfo(BaseModel):
    frame_num: int = Field(description="Counted from `start`")
    pts_time: float = Field(description="Seconds from the beginning of the source")
    is_keyframe: bool
    frame_type: str = Field(description="I, P, B or ?")


class Timeline(BaseModel):
    frames: list[FrameInfo]
    next_start: float | None = Field(
        description="Pass as `start` for the next page; null at the end"
    )


def frame_timeline(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    start: Annotated[float, Field(ge=0)] = 0,
    end: Annotated[float | None, Field(gt=0)] = None,
    limit: Annotated[int, Field(ge=1, le=1000)] = 120,
) -> Timeline:
    """List single frames with timestamp, type (I/P/B) and keyframe
    flag, one page at a time. For a summary of a whole video use
    analyze_video.
    """
    if end is not None and end <= start:
        raise ToolError("end must be greater than start.")
    src, opts = _source(source)
    infos: list[FrameInfo] = []
    following = None
    # the picture itself is not needed: decode to a tiny gray one
    with decoder(
        src, [*opts, "-ss", f"{start:.3f}"], "gray", **{"-vf": "scale=16:16", **_METADATA}
    ) as gear:
        for _, meta in frames_of(gear):
            if meta is None:
                break
            at = start + meta["pts_time"]
            if end is not None and at >= end:
                break
            if len(infos) == limit:
                following = (
                    math.floor(at * 1000) / 1000
                )  # not past this frame: seeking drops earlier ones
                break
            infos.append(FrameInfo(**{**meta, "pts_time": round(at, 6)}))
    return Timeline(frames=infos, next_start=following)


# ------------------------------------------------------------- analysis

MAX_LISTED = 200  # scenes or ranges returned
# Same measures and defaults as FFmpeg's blackdetect, freezedetect and
# scene score.
_BLACK_PIXEL = 0.10 * 255
_BLACK_SHARE = 0.98
# A sudden change, for the storyboard: its scene score, how many times
# the 80th percentile around it that is, and the seconds between two of
# them. Set with handheld and edited footage and plain slides.
_CHANGE_SCORE = 0.05
_CHANGE_RATIO = 4
_CHANGE_GAP = 0.1
_FROZEN_DIFF = 0.001 * 255


class Span(BaseModel):
    start: float
    end: float


class VfrInfo(BaseModel):
    is_vfr: bool
    min_interval: float = Field(description="Seconds between two frames")
    median_interval: float
    max_interval: float


class GopInfo(BaseModel):
    keyframes: int
    min_length: int = Field(description="Frames from one keyframe to the next")
    mean_length: float
    max_length: int
    i_frames: int
    p_frames: int
    b_frames: int


class Analysis(BaseModel):
    """Fields of checks that did not run are null."""

    duration_sec: float
    frames: int = Field(description="Frames looked at")
    scene_count: int | None = None
    scenes: list[Span] | None = Field(None, description=f"At most {MAX_LISTED}")
    black: list[Span] | None = None
    frozen: list[Span] | None = Field(
        None, description="Picture does not change; black parts are not repeated here"
    )
    vfr: VfrInfo | None = None
    gop: GopInfo | None = None


class _Scan:
    """Per-frame measurements of a whole source, from one decode to
    small gray frames.
    """

    def __init__(self, job: jobs.Job, src: str, opts: list[str], sample_fps: float | None = None):
        vf = ",".join(filter(None, [sample_fps and f"fps={sample_fps:g}", "scale=160:-2"]))
        pts, diff, dark, self.types, self.keys = [], [], [], [], []
        previous = None
        with decoder(src, opts, "gray", **{"-vf": vf, **_METADATA}) as gear:
            total = float(gear.metadata.get("source_duration_sec") or 0)
            for frame, meta in frames_of(gear):
                job.check()
                if meta is None:
                    break
                pts.append(meta["pts_time"])
                self.types.append(meta["frame_type"])
                self.keys.append(meta["is_keyframe"])
                diff.append(
                    0.0 if previous is None else float(cv2.absdiff(frame, previous).mean())
                )
                dark.append(float((frame <= _BLACK_PIXEL).mean()))
                previous = frame
                job.report(meta["pts_time"], total)
        job.check()
        if not pts:
            raise ToolError("The source has no readable frames.")
        self.pts, self.diff = np.array(pts), np.array(diff)
        # FFmpeg's scene score: a jump in the frame difference, so
        # steady motion does not count.
        self.score = np.minimum(self.diff, np.abs(np.diff(self.diff, prepend=0.0))) / 100
        self.black = np.array(dark) >= _BLACK_SHARE
        self.gaps = np.diff(self.pts)
        self.end = float(self.pts[-1] + (np.median(self.gaps) if len(self.gaps) else 0))

    def scenes(self, threshold: float) -> list[Span]:
        cuts = [float(self.pts[i]) for i in np.flatnonzero(self.score > threshold)]
        edges = [float(self.pts[0]), *cuts, self.end]
        return [_span(a, b) for a, b in itertools.pairwise(edges)]

    def changes(self) -> list[float]:
        """Times where the picture changes suddenly, strongest first.
        Finds cuts too weak for the scene threshold, such as one between
        two dark pictures. Each must stand out from the second on either
        side, so a shaking camera does not count.
        """
        # ponytail: slow with thousands of changes (1 s for 3,600); keep
        # `found` sorted and bisect it if that matters
        found: list[float] = []
        weak = np.flatnonzero(self.score > _CHANGE_SCORE)
        weak = weak[weak > 1]  # the first difference always looks like a jump
        for i in weak[np.argsort(-self.score[weak], kind="stable")]:
            at = float(self.pts[i])
            a, b = np.searchsorted(self.pts, (at - 1, at + 1))
            if self.score[i] > _CHANGE_RATIO * np.percentile(self.score[a:b], 80) and all(
                abs(at - other) >= _CHANGE_GAP for other in found
            ):
                found.append(at)
        return found


def spans(
    pts: np.ndarray, end: float, mask: np.ndarray, min_sec: float, lead: int = 0
) -> list[Span]:
    """Runs of True lasting `min_sec`. `lead`: frames before the run
    that belong to it.
    """
    steps = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    times = np.append(pts, end)
    runs = [
        (times[max(a - lead, 0)], times[b]) for a, b in zip(steps[::2], steps[1::2], strict=True)
    ]
    return [_span(a, b) for a, b in runs if b - a >= min_sec - 1e-6]


def _span(a: float, b: float) -> Span:
    return Span(start=round(float(a), 3), end=round(float(b), 3))


Check = Literal["scenes", "black", "frozen", "vfr", "gop"]


def _analyze(
    job: jobs.Job,
    src: str,
    opts: list[str],
    checks: set[str],
    threshold: float,
    sample_fps: float | None,
    min_range_sec: float,
) -> Analysis:
    scan = _Scan(job, src, opts, sample_fps)
    data = Analysis(duration_sec=round(scan.end, 3), frames=len(scan.pts))
    if "scenes" in checks:
        scenes = scan.scenes(threshold)
        data.scene_count, data.scenes = len(scenes), scenes[:MAX_LISTED]
    if "black" in checks:
        data.black = spans(scan.pts, scan.end, scan.black, min_range_sec)[:MAX_LISTED]
    if "frozen" in checks:
        same = (scan.diff < _FROZEN_DIFF) & ~scan.black
        same[0] = False
        data.frozen = spans(scan.pts, scan.end, same, min_range_sec, lead=1)[:MAX_LISTED]
    if "vfr" in checks and len(scan.gaps):
        median = float(np.median(scan.gaps))
        uneven = np.abs(scan.gaps - median).max() > max(
            0.002, 0.1 * median
        )  # containers round to 1 ms
        low, high = float(scan.gaps.min()), float(scan.gaps.max())
        data.vfr = VfrInfo(
            is_vfr=bool(uneven),
            min_interval=round(low, 6),
            median_interval=round(median, 6),
            max_interval=round(high, 6),
        )
    if "gop" in checks:
        lengths = np.diff([*np.flatnonzero(scan.keys), len(scan.keys)])
        if len(lengths):
            data.gop = GopInfo(
                keyframes=len(lengths),
                min_length=int(lengths.min()),
                mean_length=round(float(lengths.mean()), 1),
                max_length=int(lengths.max()),
                i_frames=scan.types.count("I"),
                p_frames=scan.types.count("P"),
                b_frames=scan.types.count("B"),
            )
    return data


Threshold = Annotated[
    float, Field(gt=0, lt=1, description="Lower finds more cuts (FFmpeg scene score)")
]


async def analyze_video(
    ctx: Context,
    source: Annotated[str, Field(description=SOURCE_DOC)],
    checks: Annotated[list[Check] | None, Field(min_length=1, description="Default: all")] = None,
    scene_threshold: Threshold = 0.3,
    sample_fps: Annotated[
        float | None,
        Field(
            gt=0,
            le=240,
            description="Look at fewer frames per second; not possible with vfr and gop",
        ),
    ] = None,
    min_range_sec: Annotated[
        float, Field(gt=0, description="Shortest black or frozen part to report")
    ] = 0.5,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[Analysis]]:
    """Measure a whole video: scene cuts, black and frozen parts,
    variable frame rate, and GOP structure (keyframe distance, I/P/B
    counts). Numbers only; use storyboard to see the scenes.
    """
    wanted = set(checks or Check.__args__)
    if sample_fps:
        if checks and wanted & {"vfr", "gop"}:
            raise ToolError("vfr and gop need every frame: drop sample_fps or those checks.")
        wanted -= {"vfr", "gop"}
    src, opts = await asyncio.to_thread(_source, source)

    def work(job: jobs.Job):
        return _analyze(job, src, opts, wanted, scene_threshold, sample_fps, min_range_sec), []

    return await jobs.run(ctx, "analyze_video", work, background)


class Storyboard(BaseModel):
    duration_sec: float
    scene_count: int
    scenes: list[Span] = Field(description=f"At most {MAX_LISTED}")
    tiles: list[float] = Field(
        description="Timestamps of the pictures, left to right, top to bottom"
    )
    skipped: list[Span] = Field(
        description="Parts between two sudden changes that have no picture here: look at them "
        f"with extract_frames. At most {MAX_LISTED}. Empty is no proof that nothing was missed: "
        "small or gradual changes are not noticed"
    )


def _tiles(scenes: list[Span], limit: int) -> list[tuple[int, float]]:
    """`(scene number, timestamp)` of up to `limit` pictures: the middle
    of each scene, or, with fewer scenes than tiles, several per scene
    in proportion to its length (at least 1 s apart).
    """
    if len(scenes) >= limit:
        picked = [round(i * (len(scenes) - 1) / max(1, limit - 1)) for i in range(limit)]
        return [(i + 1, (scenes[i].start + scenes[i].end) / 2) for i in picked]
    counts = [1] * len(scenes)
    lengths = [s.end - s.start for s in scenes]
    while sum(counts) < limit:
        i = max(range(len(scenes)), key=lambda k: lengths[k] / counts[k])
        if lengths[i] / (counts[i] + 1) < 1:
            break
        counts[i] += 1
    return [
        (i + 1, s.start + lengths[i] * (k + 0.5) / counts[i])
        for i, s in enumerate(scenes)
        for k in range(counts[i])
    ]


def _split(scenes: list[Span], cuts: Iterable[float]) -> list[Span]:
    """The scenes, cut further at `cuts`."""
    edges = sorted({s.start for s in scenes} | {round(c, 3) for c in cuts} | {scenes[-1].end})
    return [_span(a, b) for a, b in itertools.pairwise(edges)]


async def storyboard(
    ctx: Context,
    source: Annotated[str, Field(description=SOURCE_DOC)],
    max_tiles: Annotated[int, Field(ge=1, le=36)] = 16,
    scene_threshold: Threshold = 0.3,
    max_dim: MaxDim = 1280,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[Storyboard]]:
    """Watch a whole video in one image: a grid with pictures from every
    scene, each labelled with scene number and time, plus the list of
    scenes and of the parts it has no picture of. The cheapest way to
    understand a video, but it can miss something short; look closer
    with grab_frame or extract_frames.
    """
    src, opts = await asyncio.to_thread(_source, source)

    def work(job: jobs.Job):
        scan = _Scan(job, src, opts)
        scenes = scan.scenes(scene_threshold)
        starts = [s.start for s in scenes]
        changes = [c for c in scan.changes() if round(c, 3) not in starts]
        # Half of the spare pictures go to sudden changes inside scenes,
        # the rest is spread over the video.
        spare = max(0, max_tiles - len(scenes) + 1) // 2
        frames, labels, times = [], [], []
        for _, at in _tiles(_split(scenes, changes[:spare]), max_tiles):
            job.check()
            number = bisect.bisect_right(starts, at)
            frames.append(media.fit(_grab(src, opts, at), 640))
            labels.append(f"#{number} {at:.1f}s")
            times.append(round(at, 3))
        data = Storyboard(
            duration_sec=round(scan.end, 3),
            scene_count=len(scenes),
            scenes=scenes[:MAX_LISTED],
            tiles=times,
            skipped=[
                part
                for part in _split(scenes, changes)
                if not any(part.start <= t < part.end for t in times)
            ][:MAX_LISTED],
        )
        sheet = media.contact_sheet(frames, labels)
        return data, [media.to_image(sheet, max_dim).to_image_content()]

    return await jobs.run(ctx, "storyboard", work, background)


# ------------------------------------------ devices (FMM_ALLOW_DEVICES)


CAMERA = {"CAP_PROP_OPEN_TIMEOUT_MSEC": 5000, "CAP_PROP_READ_TIMEOUT_MSEC": 5000}


class CaptureResult(BaseModel):
    width: int
    height: int


class Region(BaseModel):
    left: int = Field(ge=0)
    top: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)


def capture_screenshot(
    monitor: Annotated[
        int | None,
        Field(
            ge=0, description="Monitor index from list_capture_devices; 0 = all, default primary"
        ),
    ] = None,
    region: Region | None = None,
    max_dim: MaxDim = 1024,
) -> Annotated[CallToolResult, CaptureResult]:
    """Take a screenshot of a monitor, or a region of it, as an
    image.
    """
    index = screengear_monitor(monitor)
    with only_capture(index):
        try:
            gear = ScreenGear(
                monitor=index, logging=False, **(region.model_dump() if region else {})
            ).start()
        except (RuntimeError, ValueError, OSError) as e:
            raise ToolError(f"Screen capture failed (is a display available?): {e}") from None
        try:
            frame = gear.read()
        finally:
            gear.stop()
    if frame is None:
        raise ToolError("Screen capture returned no frame.")
    h, w = frame.shape[:2]
    return result(
        CaptureResult(width=w, height=h), media.to_image(frame, max_dim).to_image_content()
    )


def capture_camera_snapshot(
    device: Annotated[int, Field(ge=0, description="Camera index from list_capture_devices")] = 0,
    warmup_frames: Annotated[int, Field(ge=0, le=60)] = 5,
    max_dim: MaxDim = 768,
) -> Annotated[CallToolResult, CaptureResult]:
    """Take one picture with a camera."""
    try:
        gear = CamGear(source=device, logging=False, **CAMERA).start()
    except (RuntimeError, ValueError) as e:
        raise ToolError(f"Cannot open camera {device}: {e}") from None
    try:
        frame = None
        for _ in range(warmup_frames + 1):  # let exposure and white balance settle
            frame = gear.read()
    finally:
        gear.stop()
    if frame is None:
        raise ToolError(f"Camera {device} returned no frame.")
    h, w = frame.shape[:2]
    return result(
        CaptureResult(width=w, height=h), media.to_image(frame, max_dim).to_image_content()
    )


TOOLS = [
    (grab_frame, READ_ONLY_OPEN),
    (extract_frames, READ_ONLY_OPEN),
    (extract_keyframes, READ_ONLY_OPEN),
    (frame_timeline, READ_ONLY_OPEN),
    (analyze_video, READ_ONLY_OPEN),
    (storyboard, READ_ONLY_OPEN),
]
DEVICE_TOOLS = [(capture_screenshot, READ_ONLY), (capture_camera_snapshot, READ_ONLY)]
