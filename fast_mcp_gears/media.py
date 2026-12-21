"""Frames to model content: JPEG images and contact sheets."""

from __future__ import annotations

import math
from collections.abc import Sequence

import cv2
import numpy as np
from mcp.server.mcpserver.utilities.types import Image


def _bgr(frame: np.ndarray) -> np.ndarray:
    """Accept only uint8 BGR `(H, W, 3)`. A 2D frame is refused:
    stacked-plane YUV from `frame_format="null"` (e.g. `(540, 640)` for
    640x360) cannot be told apart from gray by shape, so frames for the
    model must be decoded as `bgr24`.
    """
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3 or frame.size == 0:
        raise ValueError(
            f"expected a uint8 BGR frame (H, W, 3), got {frame.dtype} {frame.shape}; "
            "decode with frame_format='bgr24'"
        )
    return frame


def fit(frame: np.ndarray, max_dim: int) -> np.ndarray:
    """Downscale so the longest side is at most `max_dim` (never
    upscales).
    """
    h, w = frame.shape[:2]
    scale = max_dim / max(h, w)
    if scale >= 1:
        return frame
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


def to_jpeg(frame: np.ndarray, max_dim: int = 768, quality: int = 85) -> bytes:
    ok, buf = cv2.imencode(".jpg", fit(_bgr(frame), max_dim), [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return buf.tobytes()


def to_image(frame: np.ndarray, max_dim: int = 768, quality: int = 85) -> Image:
    """A frame as MCP image content."""
    return Image(data=to_jpeg(frame, max_dim, quality), format="jpeg")


def contact_sheet(
    frames: Sequence[np.ndarray],
    labels: Sequence[str] | None = None,
    cols: int | None = None,
    tile: int = 320,
) -> np.ndarray:
    """Grid of frames (each fitted into a `tile`-wide cell, letterboxed)
    with optional labels such as timestamps drawn in each cell's
    bottom-left corner.
    """
    if not frames:
        raise ValueError("contact sheet needs at least one frame")
    if labels is not None and len(labels) != len(frames):
        raise ValueError("labels must match frames one to one")
    frames = [_bgr(f) for f in frames]
    h0, w0 = frames[0].shape[:2]
    cell_w, cell_h = tile, max(1, round(tile * h0 / w0))
    cols = cols or math.ceil(math.sqrt(len(frames)))
    rows = math.ceil(len(frames) / cols)
    sheet = np.zeros((rows * cell_h, cols * cell_w, 3), np.uint8)
    for i, frame in enumerate(frames):
        h, w = frame.shape[:2]
        scale = min(cell_w / w, cell_h / h)
        small = cv2.resize(
            frame,
            (max(1, round(w * scale)), max(1, round(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
        r, c = divmod(i, cols)
        y = r * cell_h + (cell_h - small.shape[0]) // 2
        x = c * cell_w + (cell_w - small.shape[1]) // 2
        sheet[y : y + small.shape[0], x : x + small.shape[1]] = small
        if labels:
            # White on a black box: an outline alone is lost on white or
            # finely detailed frames.
            x0, y0 = c * cell_w + 6, (r + 1) * cell_h - 8
            (tw, th), base = cv2.getTextSize(labels[i], cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(
                sheet, (x0 - 3, y0 - th - 3), (x0 + tw + 3, y0 + base), (0, 0, 0), cv2.FILLED
            )
            cv2.putText(
                sheet,
                labels[i],
                (x0, y0),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
    return sheet
