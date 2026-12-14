"""Inspect and discovery tools (group `inspect`, PLAN §6.1)."""

from __future__ import annotations

import asyncio
import functools
import importlib.metadata
import importlib.util
import os
import platform
import subprocess
import sys
from collections.abc import Callable
from typing import Literal

import cv2
from deffcode.ffhelper import get_supported_vdecoders
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field
from vidgear.gears.helper import (
    check_gstreamer_support,
    get_supported_demuxers,
    get_supported_pixfmts,
    get_supported_vencoders,
)

from ..config import settings

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

# Optional backends, probed without importing them.
_BACKENDS = ("mss", "dxcam", "picamera2", "aiortc", "simplejpeg", "zmq", "uvicorn", "starlette", "yt_dlp")


def _ffmpeg_lines(ffmpeg: str, flag: str) -> list[str]:
    try:
        out = subprocess.run(
            [ffmpeg, "-hide_banner", flag],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise ToolError(f"`ffmpeg {flag}` failed: {type(e).__name__}") from None
    return [line.strip() for line in out.splitlines() if line.strip()]


def _after(lines: list[str], marker: Callable[[str], bool]) -> list[str]:
    """Lines after the first one matching `marker`."""
    idx = next((i for i, line in enumerate(lines) if marker(line)), len(lines))
    return lines[idx + 1 :]


def _protocols(ffmpeg: str) -> list[str]:
    lines = _ffmpeg_lines(ffmpeg, "-protocols")
    return sorted({p for p in _after(lines, lambda s: s.startswith("Supported")) if not p.endswith(":")})


def _hwaccels(ffmpeg: str) -> list[str]:
    return _after(_ffmpeg_lines(ffmpeg, "-hwaccels"), lambda s: s.startswith("Hardware"))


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
CapabilityKind = Literal["encoders", "decoders", "demuxers", "pixfmts", "protocols", "hwaccels", "filters"]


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


# --------------------------------------------------------------------------- tools


class FFmpegInfo(BaseModel):
    path: str
    version: str
    configuration: list[str] = Field(description="Build flags, e.g. --enable-libx264")


class SystemInfo(BaseModel):
    versions: dict[str, str]
    ffmpeg: FFmpegInfo
    hwaccels: list[str]
    backends: dict[str, bool] = Field(description="Optional capture/serve/network backends installed")
    gstreamer: bool = Field(description="OpenCV built with GStreamer")
    display: bool = Field(description="A display is available for screen capture")
    toolsets: list[str]
    roots: list[str] = Field(description="Directories inputs may be read from")
    output_dir: str = Field(description="The only directory outputs are written to")
    allow_private_urls: bool
    allow_devices: bool
    limits: dict[str, int]


def _system_info() -> SystemInfo:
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


async def system_info() -> SystemInfo:
    """Report versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and its build flags,
    hardware accelerators, optional backends, display availability, enabled toolsets, readable
    roots, the output directory and limits. Call this first to learn what this server can do here.
    """
    return await asyncio.to_thread(_system_info)


class Capabilities(BaseModel):
    kind: str
    count: int
    items: list[str]
    bits_per_pixel: dict[str, int] | None = Field(None, description="Only for kind=pixfmts")


def _list_capabilities(kind: str, filter: str | None) -> Capabilities:
    ffmpeg = settings().ffmpeg
    items = [i for i in _capability(ffmpeg, kind) if not filter or filter.lower() in i.lower()]
    bpp = None
    if kind == "pixfmts":
        table = get_supported_pixfmts(ffmpeg)
        bpp = {i: table[i] for i in items}
    return Capabilities(kind=kind, count=len(items), items=items, bits_per_pixel=bpp)


async def list_ffmpeg_capabilities(kind: CapabilityKind, filter: str | None = None) -> Capabilities:
    """List what this FFmpeg build supports: video `encoders`, video `decoders`, `demuxers`,
    `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`. `filter` keeps
    names containing that substring (case-insensitive). Results are cached per process.
    """
    return await asyncio.to_thread(_list_capabilities, kind, filter)


TOOLS = [(system_info, READ_ONLY), (list_ffmpeg_capabilities, READ_ONLY)]
