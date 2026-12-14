"""Frames: seeing video (group `frames`, PLAN §6.2)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Literal

import cv2
import numpy as np
from deffcode import Sourcer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult
from pydantic import BaseModel, Field
from vidgear.gears import CamGear, FFGear, ScreenGear

from .. import media
from ..config import settings
from . import OUTPUT_DOC, READ_ONLY, READ_ONLY_OPEN, SOURCE_DOC, OutputFile, link, output, output_file, result, source

MAX_FRAMES = 64
MAX_IMAGES = 16
READ_TIMEOUT = 30.0  # seconds to wait for a decoded frame (stalled URLs)

MaxDim = Annotated[int, Field(ge=64, le=2048, description="Longest side of the returned image, in pixels")]


def _grab(src: str, opts: list[str], at: float) -> np.ndarray:
    """One BGR frame at `at` seconds (input seeking: fast, lands on the exact frame)."""
    prefixes = [*opts, "-ss", f"{at:.3f}"] if at > 0 else opts
    try:
        gear = FFGear(source=src, frame_format="bgr24", custom_ffmpeg=settings().ffmpeg, **{"-ffprefixes": prefixes})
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


def _grab_frame(value: str, at_sec: float, max_dim: int, save_as: str | None, overwrite: bool) -> CallToolResult:
    src, opts = source(value)
    out = output(save_as, overwrite) if save_as else None
    frame = _grab(src, opts, at_sec)
    saved = _save(frame, out) if out else None
    h, w = frame.shape[:2]
    data = FrameResult(at_sec=at_sec, width=w, height=h, saved=saved)
    return result(data, media.to_image(frame, max_dim).to_image_content())


async def grab_frame(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    at_sec: Annotated[float, Field(ge=0)] = 0,
    max_dim: MaxDim = 768,
    save_as: Annotated[str | None, Field(description=f"Also save at full size. {OUTPUT_DOC}")] = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, FrameResult]:
    """See one frame of a video at `at_sec` seconds, as an image."""
    return await asyncio.to_thread(_grab_frame, source, at_sec, max_dim, save_as, overwrite)


class FramesResult(BaseModel):
    timestamps: list[float]
    width: int = Field(description="Decoded frame size, before resizing for the model")
    height: int
    files: list[OutputFile] = Field(default_factory=list, description="Only for return_as=files")


def _timestamps(src: str, opts: list[str], every_sec: float | None, count: int) -> list[float]:
    try:
        meta = Sourcer(src, custom_ffmpeg=settings().ffmpeg, **{"-ffprefixes": opts}).probe_stream().retrieve_metadata()
    except (RuntimeError, ValueError, AssertionError) as e:
        raise ToolError(f"Cannot probe source: {e}") from None
    duration = float(meta.get("source_duration_sec") or 0)
    if duration <= 0:
        raise ToolError("Source has no known duration (live stream?); pass explicit timestamps.")
    if every_sec:
        n = int(duration // every_sec) + 1
        if n > MAX_FRAMES:
            raise ToolError(f"every_sec={every_sec:g} gives {n} frames; the limit is {MAX_FRAMES}.")
        return [round(i * every_sec, 3) for i in range(n) if i * every_sec < duration]
    return [round(duration * (i + 0.5) / count, 3) for i in range(count)]  # cell centres, never the very end


def _extract(
    value: str, timestamps: list[float] | None, every_sec: float | None, count: int, return_as: str,
    max_dim: int, save_dir: str | None, overwrite: bool,
) -> CallToolResult:
    src, opts = source(value)
    ts = sorted(set(timestamps)) if timestamps else _timestamps(src, opts, every_sec, count)
    if return_as == "images" and len(ts) > MAX_IMAGES:
        raise ToolError(f"{len(ts)} frames as separate images is too many (max {MAX_IMAGES}); use a contact sheet.")
    # ponytail: one seek + decode per timestamp; a single fps/select pass wins past ~50 frames.
    frames = [_grab(src, opts, t) for t in ts]
    h, w = frames[0].shape[:2]
    data = FramesResult(timestamps=ts, width=w, height=h)
    if return_as == "files":
        folder = save_dir or f"{Path(value).stem or 'frames'}_frames"
        data.files = [_save(f, output(f"{folder}/{t:09.3f}.jpg", overwrite)) for f, t in zip(frames, ts, strict=True)]
        return result(data, *(link(f) for f in data.files))
    if return_as == "images":
        return result(data, *(media.to_image(f, max_dim).to_image_content() for f in frames))
    sheet = media.contact_sheet(frames, [f"{t:.2f}s" for t in ts])
    return result(data, media.to_image(sheet, max_dim).to_image_content())


async def extract_frames(
    source: Annotated[str, Field(description=SOURCE_DOC)],
    timestamps: Annotated[list[Annotated[float, Field(ge=0)]] | None, Field(max_length=MAX_FRAMES)] = None,
    every_sec: Annotated[float | None, Field(gt=0)] = None,
    count: Annotated[int, Field(ge=1, le=MAX_FRAMES)] = 9,
    return_as: Literal["contact_sheet", "images", "files"] = "contact_sheet",
    max_dim: MaxDim = 1024,
    save_dir: Annotated[str | None, Field(
        description="Folder for return_as=files, relative to the output directory")] = None,
    overwrite: bool = False,
) -> Annotated[CallToolResult, FramesResult]:
    """See several moments of a video. Pick frames by explicit `timestamps`, one `every_sec`
    seconds, or `count` evenly spaced (default 9). Returned as one labelled contact sheet (default,
    cheapest), separate `images`, or JPEG `files` in the output directory (`return_as`).
    """
    return await asyncio.to_thread(
        _extract, source, timestamps, every_sec, count, return_as, max_dim, save_dir, overwrite
    )


# --------------------------------------------------------------------------- devices (FMM_ALLOW_DEVICES)


class CaptureResult(BaseModel):
    width: int
    height: int


def _screenshot(monitor: int | None, region: dict[str, int] | None, max_dim: int) -> CallToolResult:
    try:
        gear = ScreenGear(monitor=monitor, logging=False, **(region or {})).start()
    except (RuntimeError, ValueError, OSError) as e:
        raise ToolError(f"Screen capture failed (is a display available?): {e}") from None
    try:
        frame = gear.read()
    finally:
        gear.stop()
    if frame is None:
        raise ToolError("Screen capture returned no frame.")
    h, w = frame.shape[:2]
    return result(CaptureResult(width=w, height=h), media.to_image(frame, max_dim).to_image_content())


class Region(BaseModel):
    left: int = Field(ge=0)
    top: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)


async def capture_screenshot(
    monitor: Annotated[int | None, Field(
        ge=0, description="Monitor index from list_capture_devices; 0 = all, default primary")] = None,
    region: Region | None = None,
    max_dim: MaxDim = 1024,
) -> Annotated[CallToolResult, CaptureResult]:
    """Take a screenshot of a monitor, or a region of it, as an image."""
    return await asyncio.to_thread(_screenshot, monitor, region.model_dump() if region else None, max_dim)


def _snapshot(device: int, warmup_frames: int, max_dim: int) -> CallToolResult:
    opts = {"CAP_PROP_OPEN_TIMEOUT_MSEC": 5000, "CAP_PROP_READ_TIMEOUT_MSEC": 5000}
    try:
        gear = CamGear(source=device, logging=False, **opts).start()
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
    return result(CaptureResult(width=w, height=h), media.to_image(frame, max_dim).to_image_content())


async def capture_camera_snapshot(
    device: Annotated[int, Field(ge=0, description="Camera index from list_capture_devices")] = 0,
    warmup_frames: Annotated[int, Field(ge=0, le=60)] = 5,
    max_dim: MaxDim = 768,
) -> Annotated[CallToolResult, CaptureResult]:
    """Take one picture with a camera."""
    return await asyncio.to_thread(_snapshot, device, warmup_frames, max_dim)


TOOLS = [(grab_frame, READ_ONLY_OPEN), (extract_frames, READ_ONLY_OPEN)]
DEVICE_TOOLS = [(capture_screenshot, READ_ONLY), (capture_camera_snapshot, READ_ONLY)]
