"""Inspect and discovery tools (group `inspect`)."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import glob
import importlib.metadata
import importlib.util
import os
import platform
import re
import subprocess
import sys
import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal

import cv2
from deffcode import Sourcer
from deffcode.ffhelper import get_supported_vdecoders
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field
from vidgear.gears.helper import (
    check_gstreamer_support,
    get_supported_demuxers,
    get_supported_pixfmts,
    get_supported_vencoders,
)

from fast_mcp_gears import encoders
from fast_mcp_gears.config import settings
from fast_mcp_gears.tools import READ_ONLY, READ_ONLY_OPEN, SOURCE_DOC, probe, source

# Optional backends, probed without importing them.
_BACKENDS = (
    "mss",
    "dxcam",
    "picamera2",
    "aiortc",
    "msgspec",
    "simplejpeg",
    "zmq",
    "uvicorn",
    "starlette",
    "yt_dlp",
)


def _ffmpeg_lines(ffmpeg: str, *flags: str) -> list[str]:
    try:
        out = subprocess.run(
            [ffmpeg, "-hide_banner", *flags],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise ToolError(f"`ffmpeg {' '.join(flags)}` failed: {type(e).__name__}") from None
    return [line.strip() for line in out.splitlines() if line.strip()]


def _after(lines: list[str], marker: Callable[[str], bool]) -> list[str]:
    """Lines after the first one matching `marker`."""
    idx = next((i for i, line in enumerate(lines) if marker(line)), len(lines))
    return lines[idx + 1 :]


def _protocols(ffmpeg: str) -> list[str]:
    lines = _ffmpeg_lines(ffmpeg, "-protocols")
    return sorted(
        {p for p in _after(lines, lambda s: s.startswith("Supported")) if not p.endswith(":")}
    )


def _hwaccels(ffmpeg: str) -> list[str]:
    return _after(_ffmpeg_lines(ffmpeg, "-hwaccels"), lambda s: s.startswith("Hardware"))


@functools.cache
def input_queue(ffmpeg: str) -> dict[str, str]:
    """A longer queue for a live input, so that none of it is lost.
    FFmpeg 9.1 no longer has the option for inputs and fails on it.
    """
    options = _ffmpeg_lines(ffmpeg, "-h", "long")
    has = any(o.startswith("-thread_queue_size") and "demuxer" in o for o in options)
    return {"-thread_queue_size": "1024"} if has else {}


@functools.cache
def graph_file(ffmpeg: str) -> str:
    """The option that reads -filter_complex from a file. FFmpeg 7 has a
    new one and calls the old one deprecated.
    """
    old = "-filter_complex_script"
    has = any(o.startswith(old) for o in _ffmpeg_lines(ffmpeg, "-h", "long"))
    return old if has else "-/filter_complex"


def _filters(ffmpeg: str) -> list[str]:
    body = _after(_ffmpeg_lines(ffmpeg, "-filters"), lambda s: s.startswith("|"))
    return [line.split()[1] for line in body if len(line.split()) > 2]


_LISTERS: dict[str, Callable[[str], list[str]]] = {
    "encoders": get_supported_vencoders,
    "decoders": get_supported_vdecoders,
    "demuxers": get_supported_demuxers,
    "pixfmts": lambda p: list(get_supported_pixfmts(p)),
    "protocols": _protocols,
    "hwaccels": _hwaccels,
    "filters": _filters,
}
CapabilityKind = Literal[
    "encoders", "decoders", "demuxers", "pixfmts", "protocols", "hwaccels", "filters"
]


@functools.cache
def _capability(ffmpeg: str, kind: str) -> tuple[str, ...]:
    return tuple(_LISTERS[kind](ffmpeg))


@functools.cache
def _ffmpeg_build(ffmpeg: str) -> tuple[str, tuple[str, ...]]:
    lines = _ffmpeg_lines(ffmpeg, "-version")
    version = lines[0].split()[2] if lines and len(lines[0].split()) > 2 else "unknown"
    config = next((line for line in lines if line.startswith("configuration:")), "")
    return version, tuple(config.removeprefix("configuration:").split())


def _version(dist: str) -> str:
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def _display_available() -> bool:
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


# ---------------------------------------------------------------- tools


class FFmpegInfo(BaseModel):
    path: str
    version: str
    configuration: list[str] = Field(description="Build flags, e.g. --enable-libx264")


class SystemInfo(BaseModel):
    versions: dict[str, str]
    ffmpeg: FFmpegInfo
    hwaccels: list[str]
    video_encoders: dict[str, dict[str, str]] = Field(
        description="For transcode_video, by hw and codec: ok, or why it cannot be used. "
        "Hardware encoders are really tried, so ok means that the driver works"
    )
    backends: dict[str, bool] = Field(
        description="Optional capture/serve/network backends installed"
    )
    gstreamer: bool = Field(description="OpenCV built with GStreamer")
    display: bool = Field(description="A display is available for screen capture")
    toolsets: list[str]
    roots: list[str] = Field(description="Directories inputs may be read from")
    output_dir: str = Field(description="The only directory outputs are written to")
    allow_private_urls: bool
    allow_devices: bool
    limits: dict[str, int]


def system_info() -> SystemInfo:
    """Report versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg
    binary and its build flags, which video encoders really work here
    (hardware and driver included), optional backends, display
    availability, enabled toolsets, readable roots, the output directory
    and limits. Call this first to learn what this server can do here.
    """
    cfg = settings()
    version, configuration = _ffmpeg_build(cfg.ffmpeg)
    return SystemInfo(
        versions={
            "python": platform.python_version(),
            "platform": sys.platform,
            "fast-mcp-gears": _version("fast-mcp-gears"),
            "mcp": _version("mcp"),
            "vidgear": _version("vidgear"),
            "deffcode": _version("deffcode"),
            "opencv": cv2.__version__,
            "numpy": _version("numpy"),
        },
        ffmpeg=FFmpegInfo(path=cfg.ffmpeg, version=version, configuration=list(configuration)),
        hwaccels=list(_capability(cfg.ffmpeg, "hwaccels")),
        video_encoders=encoders.status(cfg.ffmpeg),
        backends={name: importlib.util.find_spec(name) is not None for name in _BACKENDS},
        gstreamer=check_gstreamer_support(),
        display=_display_available(),
        toolsets=sorted(cfg.toolsets),
        roots=[str(r) for r in cfg.roots],
        output_dir=str(cfg.output_dir),
        allow_private_urls=cfg.allow_private_urls,
        allow_devices=cfg.allow_devices,
        limits={
            "max_sessions": cfg.max_sessions,
            "session_ttl": cfg.session_ttl,
            "max_sync_seconds": cfg.max_sync_seconds,
            "max_jobs": cfg.max_jobs,
        },
    )


class Capabilities(BaseModel):
    kind: str
    count: int
    items: list[str]
    bits_per_pixel: dict[str, int] | None = Field(None, description="Only for kind=pixfmts")


def list_ffmpeg_capabilities(kind: CapabilityKind, filter: str | None = None) -> Capabilities:
    """List what this FFmpeg build supports: video `encoders`, video
    `decoders`, `demuxers`, `pixfmts` (with bits per pixel),
    `protocols`, `hwaccels` or `filters`. `filter` keeps names
    containing that substring (case-insensitive). Listed means built in,
    not that the hardware or driver is there: see `video_encoders` in
    system_info.
    """
    ffmpeg = settings().ffmpeg
    items = [i for i in _capability(ffmpeg, kind) if not filter or filter.lower() in i.lower()]
    bpp = None
    if kind == "pixfmts":
        table = get_supported_pixfmts(ffmpeg)
        bpp = {i: table[i] for i in items}
    return Capabilities(kind=kind, count=len(items), items=items, bits_per_pixel=bpp)


class ProbeResult(BaseModel):
    metadata: dict[str, Any] = Field(description="DeFFcode Sourcer metadata (source_* keys)")
    warnings: list[str] = Field(description="Things that affect decoding, each with the fix")


_FULL_ONLY = ("source_streams", "source_tags", "source_chapters", "source_programs")
_HDR_TRANSFERS = ("smpte2084", "arib-std-b67")


def _warnings(m: dict[str, Any]) -> list[str]:
    out = []
    if m.get("source_video_field_order") not in (None, "", "progressive", "unknown"):
        out.append(
            f'Interlaced ({m["source_video_field_order"]}): add filter op {{"op": "deinterlace"}}.'
        )
    sar = m.get("source_video_sar") or [1, 1]
    if sar[0] != sar[1] and 0 not in sar:
        out.append(f"Anamorphic (SAR {sar[0]}:{sar[1]}): add a scale op to get square pixels.")
    if m.get("source_video_color_transfer") in _HDR_TRANSFERS:
        out.append(
            f"HDR ({m['source_video_color_transfer']}): frames are not tone-mapped and may look "
            "washed out."
        )
    if m.get("source_video_orientation"):
        out.append(
            f"Rotated {m['source_video_orientation']:g} degrees: frames are returned upright."
        )
    if (m.get("source_video_streams") or 0) > 1:
        out.append(f"{m['source_video_streams']} video streams: the first one is used.")
    return out


def _probe(value: str, detail: str) -> ProbeResult:
    src, opts = source(value)
    metadata = probe(src, opts)
    metadata.pop("ffmpeg_binary_path", None)
    if detail == "summary":
        for key in _FULL_ONLY:
            metadata.pop(key, None)
    return ProbeResult(metadata=metadata, warnings=_warnings(metadata))


async def probe_media(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    detail: Literal["summary", "full"] = "summary",
) -> ProbeResult:
    """Inspect a video or audio source: resolution, fps, pixel format,
    codec and profile, duration, frame count, bitrates, rotation,
    SAR/DAR, colour/HDR, field order and audio. `full` adds every
    stream, tags, chapters and programs. `warnings` lists what needs a
    filter op (interlaced, anamorphic, ...).
    """
    # ponytail: the timeout returns control, but a stalled probe thread
    # lingers until FFmpeg gives up.
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_probe, source, detail), settings().max_sync_seconds
        )
    except TimeoutError:
        raise ToolError(f"Probing {source!r} timed out.") from None


class Camera(BaseModel):
    index: int
    name: str


class Monitor(BaseModel):
    index: int = Field(description="0 = all monitors combined")
    left: int
    top: int
    width: int
    height: int


class CaptureDevices(BaseModel):
    cameras: list[Camera]
    monitors: list[Monitor]
    devices_allowed: bool = Field(
        description="FMM_ALLOW_DEVICES: camera/screen capture tools are enabled"
    )


def _windows_cameras() -> list[Camera]:
    """DeFFcode takes microphones for cameras there."""
    try:
        out = subprocess.run(
            [settings().ffmpeg, "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,  # FFmpeg always fails to open "dummy"
        ).stderr
    except (OSError, subprocess.SubprocessError) as e:
        raise ToolError(f"Cannot list cameras: {type(e).__name__}") from None
    names = re.findall(r'"(.+)" \([^)]*video[^)]*\)', out)
    return [Camera(index=i, name=name) for i, name in enumerate(names)]


def _cameras() -> list[Camera]:
    if sys.platform == "win32":
        return _windows_cameras()
    try:
        found = (
            Sourcer("0", source_demuxer="auto", custom_ffmpeg=settings().ffmpeg)
            .probe_stream()
            .enumerate_devices
        )
    except (RuntimeError, ValueError, AssertionError) as e:  # deffcode raises when it finds none
        if glob.glob(
            "/dev/video*"
        ):  # there is one: its message says what is missing (v4l-utils, permission)
            raise ToolError(f"Cannot list cameras: {e}") from None
        return []
    return [Camera(index=i, name=str(name)) for i, name in found.items()]


def _monitors() -> list[Monitor]:
    if not _display_available() or importlib.util.find_spec("mss") is None:
        return []
    import mss

    try:
        with mss.MSS() as m:
            keys = ("left", "top", "width", "height")
            return [Monitor(index=i, **{k: d[k] for k in keys}) for i, d in enumerate(m.monitors)]
    except mss.exception.ScreenShotError:
        return []


def screengear_monitor(index: int | None) -> int | tuple[int, int] | None:
    """What ScreenGear needs to capture the monitor with this index in
    `list_capture_devices`. On Windows it uses dxcam, which counts from
    0 on each GPU and cannot capture all monitors at once.
    """
    if sys.platform != "win32":
        return index
    import dxcam

    monitors = {m.index: m for m in _monitors()}
    last = max(monitors, default=0)
    if index is None:  # the primary monitor, which Windows puts at 0, 0
        index = next((i for i, m in monitors.items() if i and (m.left, m.top) == (0, 0)), 1)
    if index == 0 and last == 1:
        index = 1
    if index == 0 or index not in monitors:
        raise ToolError(f"No monitor {index} to capture: on Windows, choose one from 1 to {last}.")
    want = monitors[index]
    for gpu, outputs in enumerate(dxcam.__factory.outputs):
        for i, output in enumerate(outputs):
            output.update_desc()
            box = output.desc.DesktopCoordinates
            if (box.left, box.top) == (want.left, want.top):
                return gpu, i
    raise ToolError(f"Monitor {index} cannot be captured. If it is new, restart the server.")


_captures: defaultdict[Any, threading.Lock] = defaultdict(threading.Lock)


@contextlib.contextmanager
def only_capture(monitor: int | tuple[int, int] | None) -> Iterator[None]:
    """Refuse a second capture of a monitor on Windows, where dxcam
    shares one camera per monitor: the second would ignore its region
    and, when it ends, stop the first.
    """
    if sys.platform != "win32":
        yield
        return
    if not _captures[monitor].acquire(timeout=3):  # long enough for a screenshot to finish
        raise ToolError(
            "This monitor is already being captured, and on Windows only one capture of it can "
            "run at a time. Use the session_id of its open_source session with read_frames or "
            "start_recording, or end the other capture with close_session."
        )
    try:
        yield
    finally:
        _captures[monitor].release()


def list_capture_devices(kind: Literal["cameras", "monitors", "all"] = "all") -> CaptureDevices:
    """List cameras (with the index to capture from) and monitors (index
    0 = all monitors; Windows captures only one at a time). Capturing
    needs FMM_ALLOW_DEVICES=1 (`devices_allowed`).
    """
    return CaptureDevices(
        cameras=_cameras() if kind in ("cameras", "all") else [],
        monitors=_monitors() if kind in ("monitors", "all") else [],
        devices_allowed=settings().allow_devices,
    )


TOOLS = [
    (system_info, READ_ONLY),
    (list_ffmpeg_capabilities, READ_ONLY),
    (probe_media, READ_ONLY_OPEN),
    (list_capture_devices, READ_ONLY),
]
