"""Live sessions (group `live`): open a source and look at it, record,
monitor, restream, live DASH/HLS.

`open_source` holds a source open and keeps its newest frame. The other
tools take either a `source`, which one FFmpeg process then reads with
its audio, or such a session, whose frames go through Python.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import os
import shutil
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import cv2
import numpy as np
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field
from vidgear.gears import CamGear, PiGear, ScreenGear, StreamGear
from vidgear.gears.stabilizer import Stabilizer, StabilizerMode

from fast_mcp_gears import jobs, media, safety
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import (
    OUTPUT_DOC,
    READ_ONLY_OPEN,
    SOURCE_DOC,
    WRITES,
    WRITES_OPEN,
    Background,
    OutputFile,
    ToolAnnotations,
    decoder,
    encode,
    link,
    output_file,
    probe,
    result,
    run,
    secret,
    staged,
)
from fast_mcp_gears.tools import output as _output
from fast_mcp_gears.tools import source as _source
from fast_mcp_gears.tools.edit import EVEN, H264, PatternName, Rendition
from fast_mcp_gears.tools.frames import (
    _BLACK_PIXEL,
    _BLACK_SHARE,
    _FROZEN_DIFF,
    CAMERA,
    MaxDim,
    Region,
    Span,
    spans,
)
from fast_mcp_gears.tools.inspect import input_queue, only_capture, screengear_monitor

IO_TIMEOUT = 15  # seconds without data before FFmpeg gives up on a network source
PUSH_FORMATS = {
    "rtmp": "flv",
    "rtmps": "flv",
    "rtsp": "rtsp",
    "rtsps": "rtsp",
    "srt": "mpegts",
    "udp": "mpegts",
}

Source = Annotated[str | None, Field(description=f"{SOURCE_DOC} Give this or session_id")]
SessionId = Annotated[
    str | None,
    Field(description="An open_source session, used instead of source. It has no audio"),
]
OpenSession = Annotated[
    str, Field(description="From open_source; its pictures are sent, without sound")
]
MaxDuration = Annotated[
    float | None, Field(gt=0, description="Stop by itself after this many seconds")
]
Bitrate = Annotated[str, Field(pattern=r"^\d+(\.\d+)?[kM]$", description="Such as 3M or 800k")]


def live_source(value: str) -> tuple[str, list[str]]:
    """`(input, input_options)` like `source()`, for reading at the
    speed of a player: a network source that goes silent ends after
    `IO_TIMEOUT`, and files and HTTP streams are not read faster than
    real time.
    """
    src, opts = _source(value)
    scheme = urlsplit(src).scheme.lower() if "://" in src else "file"
    if scheme != "file":
        name = "-rw_timeout" if scheme in ("http", "https", "rtmp", "rtmps") else "-timeout"
        opts = [*opts, name, str(IO_TIMEOUT * 1_000_000)]
    # the default, frame threads, delays the picture by one frame per
    # CPU
    opts = ["-thread_type", "slice", *opts]
    return src, ["-re", *opts] if scheme in ("file", "http", "https") else opts


def one_of(source: str | None, session_id: str | None) -> jobs.Job | None:
    """The open session to read from, or None to use `source`."""
    if (source is None) == (session_id is None):
        raise ToolError("Give either source or session_id.")
    return open_session(session_id) if session_id else None


def open_session(session_id: str) -> jobs.Job:
    job = jobs.get(session_id)
    if job.done:
        raise ToolError(
            f"This session has ended ({job.error or job.status}); open the source again."
        )
    if job.feed is None or job.feed.frame is None:
        raise ToolError(
            "This session has no frames (yet); use one from open_source or a receiver that gets "
            "some."
        )
    return job


def devices_allowed() -> None:
    if not settings().allow_devices:
        raise ToolError(
            "Cameras, screens and microphones are off; the server needs FMM_ALLOW_DEVICES=1."
        )


def _seconds(limit: float | None) -> float:
    """FFmpeg's own time limit, so a process that outlives a killed
    server still ends.
    """
    return min(limit or settings().max_live_seconds, settings().max_live_seconds)


# --------------------------------------------------- sources and frames


class _Source(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Camera(_Source):
    camera: int = Field(
        ge=0, description="Index from list_capture_devices. Needs FMM_ALLOW_DEVICES=1"
    )


class PiCamera(_Source):
    pi_camera: int = Field(
        ge=0, description="Raspberry Pi camera module. Needs FMM_ALLOW_DEVICES=1"
    )
    controls: dict[str, bool | int | float | list[float]] = Field(
        default={},
        description='libcamera controls, such as {"ExposureTime": 10000, "AnalogueGain": 2.0}; '
        "ones that the sensor lacks are ignored",
    )


class Screen(_Source):
    screen: int = Field(
        ge=0, description="Monitor index, 0 = all, 1 = primary. Needs FMM_ALLOW_DEVICES=1"
    )
    region: Region | None = None


class Pattern(_Source):
    pattern: PatternName = Field(description="A moving test picture")
    width: int = Field(1280, ge=16, le=3840, multiple_of=2)
    height: int = Field(720, ge=16, le=2160, multiple_of=2)


class Feed:
    """The newest frame of an open source, shared by everything that
    reads the session.
    """

    def __init__(self, job: jobs.Job, label: str, fps: float):
        self.job, self.label, self.fps = job, label, fps
        self.frame: np.ndarray | None = None
        self.gear: Any = None
        self.count = 0
        self.times: deque[float] = deque(maxlen=120)
        self.started = time.monotonic()
        self.new = threading.Condition()

    def put(self, frame: np.ndarray) -> None:
        with self.new:
            self.frame = frame
            self.count += 1
            self.times.append(time.monotonic())
            self.new.notify_all()

    def grab(self) -> np.ndarray | None:
        """The newest frame, or None once the session is over."""
        self.job.touch()
        return None if self.job.done or self.job.cancel.is_set() else self.frame

    def wait(self, after: int, timeout: float) -> np.ndarray:
        """The first frame newer than number `after`."""
        with self.new:
            if (
                not self.new.wait_for(lambda: self.count > after or self.job.done, timeout)
                or self.job.done
            ):
                raise ToolError("The source stopped delivering frames.")
            self.job.touch()
            return self.frame

    def info(self) -> LiveInfo:
        times = list(self.times)
        h, w = self.frame.shape[:2]
        span = times[-1] - times[0]  # 0 when the clock is coarse, as on Windows
        return LiveInfo(
            source=self.label,
            width=w,
            height=h,
            fps=round(self.fps, 2),
            frames=self.count,
            measured_fps=round((len(times) - 1) / span, 2) if span else None,
            last_frame_age_sec=round(time.monotonic() - times[-1], 2),
        )


class LiveInfo(BaseModel):
    source: str
    width: int
    height: int
    fps: float = Field(description="Nominal rate of the source")
    measured_fps: float | None = Field(description="Rate at which frames arrived lately")
    frames: int
    last_frame_age_sec: float = Field(
        description="Much more than 1/fps means the source has stalled"
    )


def paced(
    job: jobs.Job, grab: Callable[[], np.ndarray | None], fps: float, limit: float | None
) -> Iterator[np.ndarray]:
    """The newest frame at a steady `fps` until the job is closed, the
    source ends or `limit` seconds passed. Frames are repeated or
    skipped to keep the output as long as the clock says.
    """
    start, n = time.monotonic(), 0
    while (limit is None or n < limit * fps) and not job.cancel.wait(
        max(0, start + n / fps - time.monotonic())
    ):
        frame = grab()
        if frame is None:
            return
        yield frame
        n += 1
        job.report(n / fps, limit)


def newest(job: jobs.Job, feed: Feed, limit: float | None) -> Iterator[np.ndarray]:
    """Every frame of a session once, without those that came while the
    last one was being used.
    """
    start, seen = time.monotonic(), 0
    while (done := time.monotonic() - start) < _seconds(limit) and not job.cancel.is_set():
        frame, count = feed.grab(), feed.count
        if frame is None:
            return
        if count == seen:
            job.cancel.wait(0.005)
            continue
        seen = count
        yield frame
        job.report(done, limit)


@contextlib.contextmanager
def _device(open_gear: Callable[[], Any], what: str) -> Iterator[Any]:
    try:
        gear = open_gear()
    except (RuntimeError, ValueError, OSError, ImportError) as e:
        raise ToolError(f"Cannot open {what}: {e}") from None
    try:
        yield gear.start()
    finally:
        gear.stop()


@contextlib.contextmanager
def _screen(screen: Screen) -> Iterator[ScreenGear]:
    region = screen.region.model_dump() if screen.region else {}
    monitor = screengear_monitor(screen.screen)
    with (
        only_capture(monitor),
        _device(
            lambda: ScreenGear(monitor=monitor, logging=False, **region),
            f"screen {screen.screen}",
        ) as gear,
    ):
        yield gear


def _latest(job: jobs.Job, gear: Any, fps: float) -> Iterator[np.ndarray]:
    """Frames of a camera or screen, whose `read()` returns the newest
    one again and again.
    """
    previous = None
    while not job.cancel.wait(1 / fps) and (frame := gear.read()) is not None:
        if frame is not previous:
            yield frame
        previous = frame


def _decoded(job: jobs.Job, gear: Any) -> Iterator[np.ndarray]:
    while not job.cancel.is_set():
        with contextlib.suppress(
            TimeoutError
        ):  # short waits, so closing does not wait for a stalled source
            if (frame := gear.read(timeout=0.5)) is None:
                return
            yield frame


@contextlib.contextmanager
def _open(
    job: jobs.Job,
    source: tuple[str, list[str]] | Camera | PiCamera | Screen | Pattern,
    size: tuple[int, int] | None,
    fps: int | None,
) -> Iterator[tuple[Any, float, Iterator[np.ndarray]]]:
    """`(gear, nominal fps, frames)` of a source."""
    if isinstance(source, Camera):
        want = {"CAP_PROP_FPS": fps} if fps else {}
        if size:
            want |= {"CAP_PROP_FRAME_WIDTH": size[0], "CAP_PROP_FRAME_HEIGHT": size[1]}
        with _device(
            lambda: CamGear(source=source.camera, logging=False, **CAMERA, **want),
            f"camera {source.camera}",
        ) as gear:
            rate = fps or gear.framerate or 30.0
            yield gear, rate, _latest(job, gear, rate)
    elif isinstance(source, PiCamera):
        rate = fps or 30
        with _device(
            lambda: PiGear(
                camera_num=source.pi_camera,
                resolution=size or (640, 480),
                framerate=rate,
                logging=False,
                controls=source.controls,
            ),
            f"Pi camera {source.pi_camera}",
        ) as gear:
            yield gear, rate, _latest(job, gear, rate)
    elif isinstance(source, Screen):
        with _screen(source) as gear:
            yield gear, fps or 15, _latest(job, gear, fps or 15)
    else:
        params: dict[str, Any] = {"-vf": f"fps={fps}"} if fps else {}
        if isinstance(source, Pattern):
            # made at the wanted rate, so it needs no filter
            params = {"source_demuxer": "lavfi"}
            source = (
                f"{source.pattern}=size={source.width}x{source.height}:rate={fps or 30}",
                ["-re"],
            )
        with decoder(*source, **params) as gear:
            yield gear, fps or gear.framerate or 25.0, _decoded(job, gear)


async def open_source(
    source: Annotated[
        str | Camera | PiCamera | Screen | Pattern,
        Field(
            description=f'{SOURCE_DOC} Or {{"camera": 0}}, {{"pi_camera": 0}}, {{"screen": 1}}, '
            'or {"pattern": "testsrc2"} for a test one'
        ),
    ],
    resolution: Annotated[
        str | None,
        Field(
            pattern=r"^[1-9]\d{1,3}x[1-9]\d{1,3}$", description="Resize to this, such as 1280x720"
        ),
    ] = None,
    fps: Annotated[
        int | None, Field(ge=1, le=120, description="Default: the source's own; 15 for a screen")
    ] = None,
    stabilize: Annotated[
        Literal["kalman", "asw"] | None,
        Field(description="Remove camera shake: kalman has no delay, asw is smoother but lags"),
    ] = None,
) -> Annotated[CallToolResult, JobStatus[LiveInfo]]:
    """Open a live source (stream, camera, screen, or a file played at
    normal speed) and keep it open. Returns a session_id: look at it
    with read_frames, or pass it to start_recording, start_restream,
    start_live_adaptive_stream or start_preview_server. It carries
    pictures only, no sound. It closes with close_session, or when
    nothing has used it for a while.
    """
    if isinstance(source, str):
        label, opened = source, await asyncio.to_thread(live_source, source)
    else:
        if not isinstance(source, Pattern):
            devices_allowed()
        label, opened = (
            " ".join(f"{k}={v}" for k, v in source.model_dump(exclude_none=True).items()),
            source,
        )
    size = tuple(int(n) for n in resolution.split("x")) if resolution else None

    def work(job: jobs.Job):
        steady = Stabilizer(mode=StabilizerMode[stabilize.upper()]) if stabilize else None
        with _open(job, opened, size, fps) as (gear, rate, frames):
            feed = Feed(job, label, rate)
            feed.gear = gear
            for frame in frames:
                if size and frame.shape[1::-1] != size:
                    frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
                if steady and (frame := steady.stabilize(frame)) is None:
                    continue
                feed.put(frame)
                if feed.count == 1:
                    job.feed = feed
                    job.publish(feed.info)
        if not feed.count:
            raise ToolError("The source ended without a frame.")
        return feed.info(), []

    return await jobs.run_live("open_source", work)


class LiveFrames(BaseModel):
    at_sec: list[float] = Field(description="Seconds since the source was opened")
    width: int = Field(description="Frame size before resizing for the model")
    height: int
    measured_fps: float | None
    camera: dict[str, Any] | None = Field(
        None, description="Pi camera only: exposure, gain, sensor time, ..."
    )


def _camera_metadata(gear: Any) -> dict[str, Any] | None:
    """The plain values: a neural-network sensor also puts whole tensors
    there.
    """
    if not isinstance(gear, PiGear) or not gear.metadata:
        return None
    plain = (bool, int, float, str)
    return {
        k: v
        for k, v in gear.metadata.items()
        if isinstance(v, plain)
        or (isinstance(v, (list, tuple)) and len(v) <= 16 and all(isinstance(x, plain) for x in v))
    }


async def read_frames(
    session_id: Annotated[str, Field(description="From open_source")],
    count: Annotated[int, Field(ge=1, le=16)] = 1,
    interval_ms: Annotated[int, Field(ge=0, le=10_000, description="Time between frames")] = 500,
    return_as: Annotated[
        Literal["contact_sheet", "images"],
        Field(description="contact_sheet = one labelled grid image"),
    ] = "contact_sheet",
    max_dim: MaxDim = 768,
) -> Annotated[CallToolResult, LiveFrames]:
    """See what an open source shows right now: its newest frame, or
    `count` frames from now on.
    """
    feed: Feed = open_session(session_id).feed
    frames, ats, seen = [feed.frame], [time.monotonic() - feed.started], feed.count
    for _ in range(count - 1):
        await asyncio.sleep(interval_ms / 1000)
        frames.append(await asyncio.to_thread(feed.wait, seen, IO_TIMEOUT))
        ats.append(time.monotonic() - feed.started)
        seen = feed.count
    info = feed.info()
    data = LiveFrames(
        at_sec=[round(a, 2) for a in ats],
        width=info.width,
        height=info.height,
        measured_fps=info.measured_fps,
        camera=_camera_metadata(feed.gear),
    )
    if count > 1 and return_as == "contact_sheet":
        frames = [media.contact_sheet(frames, [f"{a:.1f}s" for a in ats])]
    return result(data, *(media.to_image(f, max_dim).to_image_content() for f in frames))


# --------------------------------------------------------------- record


# No ":" outside hw names: ALSA reads "file:" and "tee:" names as places
# to write to or commands to run.
Microphone = Annotated[
    str | None,
    Field(
        pattern=r"^((plug)?hw:\d+(,\d+)?|[^:\x00-\x1f\x7f]+)$",
        description=(
            "Also record this microphone: `default` or a PulseAudio/ALSA (`hw:0`) name on "
            "Linux, a device name on Windows, an index on macOS. Needs FMM_ALLOW_DEVICES=1"
        ),
    ),
]


def _microphone(name: str) -> tuple[str, str]:
    """`(demuxer, input)`"""
    if sys.platform == "win32":
        return "dshow", f"audio={name}"
    if sys.platform == "darwin":
        return "avfoundation", f":{name}"
    return ("alsa" if "hw:" in name else "pulse"), name


def _record(
    job: jobs.Job,
    out: Path,
    grab: Callable[[], np.ndarray | None],
    fps: float,
    limit: float | None,
    mic: str | None,
) -> tuple[OutputFile, list]:
    params: dict[str, Any] = {}
    if mic:  # keys up to `-i` belong to that input
        demuxer, name = _microphone(mic)
        params = input_queue(settings().ffmpeg) | {"-f": demuxer, "-i": name, "-acodec": "aac"}
    params |= {
        "-input_framerate": fps,
        **dict(zip(H264[::2], H264[1::2], strict=True)),
        "-vf": EVEN,
    }

    def frames() -> Iterator[np.ndarray]:
        for frame in paced(job, grab, fps, limit):
            yield frame
            job.ready.set()

    with staged(out) as tmp:
        encode(str(tmp), frames(), params, patience=10)
    f = output_file(out)
    return f, [link(f)]


async def start_recording(
    output: Annotated[str, Field(description=OUTPUT_DOC)],
    source: Source = None,
    session_id: SessionId = None,
    video_codec: Annotated[
        Literal["copy", "h264"],
        Field(
            description="copy = the source's own quality, no CPU load; h264 = encode. A session "
            "is always h264"
        ),
    ] = "copy",
    microphone: Microphone = None,
    max_duration: MaxDuration = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Record a live stream (with its audio) or an open_source session
    to a file. Returns a session_id; close_session ends the recording
    and returns the finished file.
    """
    feed_job = one_of(source, session_id)
    if microphone:
        devices_allowed()
        if not feed_job:
            raise ToolError(
                "microphone goes with session_id; a source is recorded with its own audio."
            )
    src, opts = await asyncio.to_thread(live_source, source) if source else ("", [])
    out = _output(output, overwrite)
    limit = _seconds(max_duration)

    def work(job: jobs.Job):
        if feed_job:
            return _record(job, out, feed_job.feed.grab, feed_job.feed.fps, limit, microphone)

        def progress(done: float, _: float) -> None:
            if done > 0:
                job.report(done, max_duration)
                job.ready.set()

        codec = ["-c", "copy"] if video_codec == "copy" else [*H264, "-vf", EVEN, "-c:a", "aac"]
        if os.name == "nt" and out.suffix.lower() in (".mp4", ".mov", ".m4v"):
            codec += [
                "-movflags",
                "+frag_keyframe+empty_moov",
            ]  # FFmpeg cannot be stopped gently there
        with staged(out) as tmp:
            run(
                [
                    *opts,
                    "-i",
                    src,
                    "-map",
                    "0:V:0",
                    "-map",
                    "0:a?",
                    *codec,
                    "-t",
                    f"{limit:.3f}",
                    "-y",
                    str(tmp),
                ],
                progress,
                job.cancel,
            )
            if not tmp.exists() or not tmp.stat().st_size:
                raise ToolError("Stopped before anything was recorded.")
        f = output_file(out)
        return f, [link(f)]

    return await jobs.run_live("start_recording", work)


async def record_screen(
    output: Annotated[str, Field(description=OUTPUT_DOC)],
    screen: Annotated[
        int, Field(ge=0, description="Monitor index from list_capture_devices; 0 = all")
    ] = 1,
    region: Region | None = None,
    fps: Annotated[int, Field(ge=1, le=60)] = 15,
    microphone: Microphone = None,
    max_duration: MaxDuration = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, JobStatus[OutputFile]]:
    """Record a monitor, or a region of it, to an H.264 file, optionally
    with a microphone. Returns a session_id; close_session ends the
    recording and returns the finished file.
    """
    out = _output(output, overwrite)

    def work(job: jobs.Job):
        with _screen(Screen(screen=screen, region=region)) as gear:
            return _record(job, out, gear.read, fps, _seconds(max_duration), microphone)

    return await jobs.run_live("record_screen", work)


# -------------------------------------------------------------- monitor


class StreamHealth(BaseModel):
    healthy: bool = Field(
        description="No stalls, drops, black or frozen parts, and at least 90% of the nominal rate"
    )
    watched_sec: float
    width: int
    height: int
    nominal_fps: float
    measured_fps: float
    frames: int
    stalls: list[Span] = Field(
        description="Times without a new frame, in seconds since the first one"
    )
    reconnects: int = Field(description="Times the stream ended and was opened again")
    errors: list[str] = Field(description="Why it could not be opened again")
    black: list[Span]
    frozen: list[Span]


def _monitor(
    job: jobs.Job, src: str, opts: list[str], duration: float, stall: float
) -> tuple[StreamHealth, list]:
    at, dark, diff, errors, opened = [], [], [], [], 0
    frame = previous = None
    start, fps, finished = None, 0.0, False
    while not finished and (start is None or time.monotonic() - start < duration):
        try:
            with decoder(src, opts, **{"-vf": "scale='min(768,iw)':-2"}) as gear:
                opened += 1
                fps = gear.framerate or fps or 25.0
                start = start or time.monotonic()
                last = time.monotonic()
                # a source that stays silent is dropped by FFmpeg itself
                # after IO_TIMEOUT
                while not finished:
                    job.check()
                    finished = time.monotonic() - start >= duration
                    try:
                        new = gear.read(timeout=0.5)
                    except TimeoutError:
                        if time.monotonic() - last > 2 * IO_TIMEOUT:
                            break
                        continue
                    if new is None:
                        finished = finished or bool(
                            gear.metadata.get("source_duration_sec")
                        )  # a file that ended
                        break
                    last, frame = time.monotonic(), new
                    small = cv2.cvtColor(
                        cv2.resize(new, (160, 90), interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY,
                    )
                    at.append(last - start)
                    dark.append(float((small <= _BLACK_PIXEL).mean()) >= _BLACK_SHARE)
                    diff.append(
                        255.0 if previous is None else float(cv2.absdiff(small, previous).mean())
                    )
                    previous = small
                    job.report(min(at[-1], duration), duration)
        except ToolError as e:
            if not opened:
                raise
            errors.append(str(e)[-300:])
        job.cancel.wait(0 if finished else 1)
        job.check()
    if frame is None:
        raise ToolError(
            f"No frame arrived in {duration:g} s."
            + (f" Last error: {errors[-1]}" if errors else "")
        )
    end = min(time.monotonic() - start, duration)
    times, black = np.array(at), np.array(dark)
    edges = np.append(times, max(end, times[-1]))
    steady = (
        times[times >= 1] if (times >= 1).sum() > 1 else times
    )  # a stream starts with a burst of buffered frames
    measured = float((len(steady) - 1) / (steady[-1] - steady[0])) if len(steady) > 1 else 0.0
    h, w = frame.shape[:2]
    data = StreamHealth(
        healthy=False,
        watched_sec=round(end, 2),
        width=w,
        height=h,
        nominal_fps=round(fps, 2),
        measured_fps=round(measured, 2),
        frames=len(at),
        reconnects=opened - 1,
        errors=errors[-5:],
        stalls=[
            Span(start=round(float(a), 2), end=round(float(b), 2))
            for a, b in itertools.pairwise(edges)
            if b - a >= stall
        ],
        black=spans(times, end, black, 0.5),
        frozen=spans(times, end, (np.array(diff) < _FROZEN_DIFF) & ~black, 0.5, lead=1),
    )
    data.healthy = (
        not (data.stalls or data.reconnects or errors or data.black or data.frozen)
        and measured >= 0.9 * fps
    )
    return data, [media.to_image(frame).to_image_content()]


async def monitor_stream(
    ctx: Context,
    source: Annotated[str, Field(description=SOURCE_DOC)],
    duration_sec: Annotated[float, Field(ge=1, le=3600)] = 10,
    stall_sec: Annotated[
        float, Field(ge=0.2, le=60, description="A longer wait for a frame counts as a stall")
    ] = 1,
    background: Background = False,
) -> Annotated[CallToolResult, JobStatus[StreamHealth]]:
    """Watch a stream for some time and report its health: real frame
    rate, stalls, drops, and black or frozen picture, plus the last
    frame. It reconnects when the stream drops.
    """
    src, opts = await asyncio.to_thread(live_source, source)

    def work(job: jobs.Job):
        return _monitor(job, src, opts, duration_sec, stall_sec)

    return await jobs.run(ctx, "monitor_stream", work, background)


# ------------------------------------------------------------ broadcast


class Restream(BaseModel):
    url: str = Field(description="Destination, without the stream key")


def _destination(url: str, key_ref: str | None) -> str:
    """The checked URL with the stream key in place. Messages never show
    the key: every result is redacted.
    """
    if urlsplit(url).scheme.lower() == "udp" and "{key}" in url:
        raise ToolError("udp has no stream key.")
    if key_ref is None:
        if "{key}" in url:
            raise ToolError("The URL has a {key} placeholder; name the key with stream_key_ref.")
    else:
        key = secret(key_ref)
        if "{key}" in (urlsplit(url).hostname or ""):
            raise ToolError("The stream key cannot be part of the host name.")
        safety.check_url(url.replace("{key}", "key"), settings().allow_private_urls, push=True)
        url = url.replace("{key}", key) if "{key}" in url else f"{url.rstrip('/')}/{key}"
    return safety.check_url(url, settings().allow_private_urls, push=True)


async def start_restream(
    url: Annotated[
        str,
        Field(
            description=(
                "rtmp(s), rtsp(s), srt or udp destination, without the key, such as "
                "rtmp://a.rtmp.youtube.com/live2"
            )
        ),
    ],
    source: Source = None,
    session_id: SessionId = None,
    stream_key_ref: Annotated[
        str | None,
        Field(
            description=(
                "Name of the stream key: X for FMM_SECRET_X. It is added as the last part of "
                "the URL, or where the URL says {key}. Never put the key itself in a tool call"
            )
        ),
    ] = None,
    video_bitrate: Bitrate = "3M",
    video_codec: Annotated[
        Literal["h264", "copy"],
        Field(
            description="copy sends the source's own H.264 video without re-encoding; only with "
            "source"
        ),
    ] = "h264",
    max_duration: MaxDuration = None,
) -> Annotated[CallToolResult, JobStatus[Restream]]:
    """Broadcast a source or an open_source session to a streaming
    server (YouTube, Twitch, or your own). Sends H.264 and AAC; sound is
    silence when there is none. This makes the picture public on that
    server until close_session is called. Returns a session_id once data
    flows.
    """
    feed_job = one_of(source, session_id)
    target = await asyncio.to_thread(_destination, url, stream_key_ref)
    if video_codec == "copy" and feed_job:
        raise ToolError("video_codec=copy needs a source; a session is always encoded.")
    src, opts = await asyncio.to_thread(live_source, source) if source else ("", [])
    scheme = urlsplit(target).scheme.lower()
    tail = ["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-t", f"{_seconds(max_duration):.3f}"]
    if scheme.startswith("rtsp"):
        tail += ["-rtsp_transport", "tcp"]
    tail += ["-f", PUSH_FORMATS[scheme]]
    silence = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    data = Restream(url=url)

    def video(fps: float) -> list[str]:
        return [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-tune",
            "zerolatency",
            "-pix_fmt",
            "yuv420p",
            "-b:v",
            video_bitrate,
            "-maxrate",
            video_bitrate,
            "-bufsize",
            video_bitrate,
            "-g",
            str(max(1, round(fps * 2))),
        ]  # a keyframe every 2 s, as the platforms ask for

    def work(job: jobs.Job):
        def progress(done: float, _: float) -> None:
            if done > 0:
                job.report(done, max_duration)
                job.ready.is_set() or job.publish(data)

        if feed_job:
            feed: Feed = feed_job.feed

            def frames() -> Iterator[np.ndarray]:
                for n, frame in enumerate(paced(job, feed.grab, feed.fps, max_duration)):
                    yield frame
                    if (
                        n > 2 * feed.fps and not job.ready.is_set()
                    ):  # a refused connection shows by then
                        job.publish(data)

            args = [*video(feed.fps), *tail]
            params = {
                "-ffpreheaders": ["-hide_banner", "-loglevel", "error", *silence],
                "-input_framerate": feed.fps,
                "-vf": EVEN,
                **dict(zip(args[::2], args[1::2], strict=True)),
            }
            encode(target, frames(), params, patience=5)
            return data, []
        meta = probe(src, [o for o in opts if o != "-re"])
        sound = (
            ["-map", "0:a:0"]
            if meta.get("source_has_audio")
            else [*silence, "-map", "1:a:0", "-shortest"]
        )
        picture = (
            ["-c:v", "copy"]
            if video_codec == "copy"
            else ["-vf", EVEN, *video(float(meta.get("source_video_framerate") or 25))]
        )
        run(
            [*opts, "-i", src, *sound, "-map", "0:V:0", *picture, *tail, "-y", target],
            progress,
            job.cancel,
        )
        return data, []

    return await jobs.run_live("start_restream", work)


class LiveStream(BaseModel):
    manifest: str = Field(description="Absolute path on the server")
    directory: str = Field(description="Pass this to serve_directory to play the stream")


async def start_live_adaptive_stream(
    output_dir: Annotated[
        str,
        Field(
            description="New folder for the manifest and segments, relative to the output "
            "directory"
        ),
    ],
    source: Annotated[
        str | None,
        Field(
            description="A file under the readable roots (played at normal speed) or a live "
            "stream URL. Give this or session_id"
        ),
    ] = None,
    session_id: SessionId = None,
    format: Literal["hls", "dash"] = "hls",
    ladder: Annotated[
        list[Rendition] | None,
        Field(
            max_length=4,
            description="Extra renditions; the source's own resolution is always included",
        ),
    ] = None,
    segment_sec: Annotated[int, Field(ge=1, le=10, description="Shorter means less delay")] = 2,
    max_duration: MaxDuration = None,
) -> Annotated[CallToolResult, JobStatus[LiveStream]]:
    """Turn a source or an open_source session into a live HLS or DASH
    stream: a folder that always holds the last few segments. Returns a
    session_id once it can be played; serve the folder with
    serve_directory. close_session ends the stream and leaves the last
    segments.
    """
    feed_job = one_of(source, session_id)
    src = ""
    if source:
        src, opts = await asyncio.to_thread(_source, source)
        if "://" in src and (await asyncio.to_thread(probe, src, opts)).get("source_duration_sec"):
            raise ToolError(
                "This URL is a finished video, not a live stream; use open_source and its "
                "session_id."
            )
    folder = _output(output_dir, False)
    manifest = folder / ("manifest.mpd" if format == "dash" else "master.m3u8")
    data = LiveStream(manifest=str(manifest), directory=str(folder))
    params: dict[str, Any] = {"-livestream": True, "-t": f"{_seconds(max_duration):.3f}"}
    if ladder:
        params["-streams"] = [
            {"-resolution": r.resolution, "-video_bitrate": r.video_bitrate} for r in ladder
        ]
    params |= (
        {"-seg_duration": segment_sec}
        if format == "dash"
        else {"-hls_time": segment_sec, "-hls_init_time": segment_sec}
    )

    def work(job: jobs.Job):
        def progress(done: float, _: float) -> None:
            job.report(done, max_duration)
            if not job.ready.is_set() and manifest.exists():
                job.publish(data)

        feed: Feed | None = feed_job and feed_job.feed
        params.update(
            {"-input_framerate": feed.fps}
            if feed
            else {"-video_source": src, "-ffprefixes": opts, "-progress_callback": progress}
        )
        folder.mkdir()
        try:
            gear = StreamGear(
                str(manifest),
                format=format,
                custom_ffmpeg=settings().ffmpeg,
                logging=False,
                **params,
            )
            if feed:
                try:
                    for n, frame in enumerate(paced(job, feed.grab, feed.fps, max_duration)):
                        gear.stream(frame)
                        progress(n / feed.fps, 0)
                finally:
                    gear.close(10)
                if gear.returncode:
                    raise ToolError("Streaming failed: " + "\n".join(gear.stderr_tail)[-1500:])
            else:
                job.on_stop = gear.close
                if not job.cancel.is_set():
                    gear.transcode_source()
        except ToolError:
            raise
        except (RuntimeError, ValueError, OSError) as e:
            raise ToolError(f"Streaming failed: {str(e)[-1500:]}") from None
        except Exception as e:  # CalledProcessError: FFmpeg's own words are in `stderr`
            raise ToolError(
                f"Streaming failed: {(getattr(e, 'stderr', None) or str(e))[-1500:]}"
            ) from None
        finally:
            if not manifest.exists():
                shutil.rmtree(folder, ignore_errors=True)
        if not manifest.exists():
            raise ToolError("The stream ended before its first segment was complete.")
        return data, []

    return await jobs.run_live("start_live_adaptive_stream", work)


# ------------------------------------------------------- virtual camera


class VirtualCamera(BaseModel):
    device: str = Field(description="Choose it as the camera in another program")


async def start_virtual_camera(
    session_id: OpenSession,
    device: Annotated[
        int, Field(ge=0, le=255, description="N of the v4l2loopback device /dev/videoN")
    ],
    max_duration: MaxDuration = None,
) -> Annotated[CallToolResult, JobStatus[VirtualCamera]]:
    """Show an open_source session as a camera that other programs on
    this Linux machine can use, such as a video call. Needs the
    v4l2loopback kernel module. Returns a session_id; close_session ends
    it.
    """
    feed: Feed = open_session(session_id).feed
    path = Path(f"/dev/video{device}")
    if not path.is_char_device():
        raise ToolError(
            f"There is no {path}; load the module with: sudo modprobe v4l2loopback "
            f"video_nr={device}"
        )
    data = VirtualCamera(device=str(path))

    def work(job: jobs.Job):
        def frames() -> Iterator[np.ndarray]:
            for n, frame in enumerate(paced(job, feed.grab, feed.fps, _seconds(max_duration))):
                yield frame
                if (
                    n > feed.fps and not job.ready.is_set()
                ):  # a device that takes no pictures has failed by then
                    job.publish(data)

        encode(
            str(path),
            frames(),
            {
                "-input_framerate": feed.fps,
                "-vf": EVEN,
                "-vcodec": "rawvideo",
                "-pix_fmt": "yuv420p",
                "-f": "v4l2",
            },
            patience=5,
        )
        return data, []

    return await jobs.run_live("start_virtual_camera", work)


TOOLS = [
    (
        open_source,
        ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
        ),
    ),
    (read_frames, ToolAnnotations(readOnlyHint=True, idempotentHint=False, openWorldHint=True)),
    (start_recording, WRITES_OPEN),
    (monitor_stream, READ_ONLY_OPEN),
    (start_restream, WRITES_OPEN),
    (start_live_adaptive_stream, WRITES_OPEN),
]
DEVICE_TOOLS = [(record_screen, WRITES)]
if sys.platform == "linux":
    DEVICE_TOOLS.append((start_virtual_camera, WRITES))
