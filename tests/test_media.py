"""Frames to model content, and the lavfi fixtures themselves."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from deffcode import Sourcer
from vidgear.gears import FFGear

from fast_mcp_gears import media
from tests.conftest import CLIPS, FFMPEG


def test_to_jpeg_fits_max_dim():
    frame = np.full((1080, 1920, 3), 128, np.uint8)
    img = cv2.imdecode(
        np.frombuffer(media.to_jpeg(frame, max_dim=768), np.uint8), cv2.IMREAD_COLOR
    )
    assert img.shape == (432, 768, 3)
    small = np.zeros((50, 100, 3), np.uint8)  # already small: never upscaled
    img = cv2.imdecode(np.frombuffer(media.to_jpeg(small), np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == (50, 100, 3)


@pytest.mark.parametrize("shape", [(540, 640), (640, 360), (240, 320, 4)])
def test_non_bgr_rejected(shape):
    # (540, 640) is FFGear frame_format="null" for 640x360: wider than
    # tall, so no shape heuristic can tell it from gray. Only (H, W, 3)
    # BGR is accepted.
    with pytest.raises(ValueError, match="bgr24"):
        media.to_jpeg(np.zeros(shape, np.uint8))


def test_contact_sheet_grid_and_labels():
    frames = [np.full((240, 320, 3), i * 40, np.uint8) for i in range(5)]
    sheet = media.contact_sheet(frames, labels=[f"{i}.0s" for i in range(5)], tile=160)
    assert sheet.shape == (2 * 120, 3 * 160, 3)  # 5 frames -> 3 cols x 2 rows
    assert sheet[-1, -1].sum() == 0  # unused cell stays black
    # A label on a white frame sits on a black box, so it stays legible.
    white = media.contact_sheet([np.full((240, 320, 3), 255, np.uint8)], labels=["9.0s"])
    corner = white[-20:, :60]
    assert (corner == 0).all(axis=2).sum() > 100
    assert (corner == 255).all(axis=2).sum() > 20
    mixed = media.contact_sheet(
        [frames[0], np.zeros((100, 100, 3), np.uint8)], tile=160
    )  # letterboxed
    assert mixed.shape == (120, 320, 3)
    with pytest.raises(ValueError, match="label"):
        media.contact_sheet(frames, labels=["one"])


def test_real_frame_to_image(clip):
    stream = FFGear(
        source=str(clip("basic.mp4")), frame_format="bgr24", custom_ffmpeg=FFMPEG, logging=False
    )
    stream.start()
    try:
        frame = stream.read()
    finally:
        stream.stop()
    assert frame is not None and frame.shape == (240, 320, 3)
    image = media.to_image(frame)
    assert image._mime_type == "image/jpeg" and image.data[:2] == b"\xff\xd8"


@pytest.mark.parametrize("name", list(CLIPS))
def test_fixture_clips(clip, name):
    meta = Sourcer(str(clip(name)), custom_ffmpeg=FFMPEG).probe_stream().retrieve_metadata()
    assert meta["source_has_video"] and meta["source_video_resolution"] == [320, 240]
    if name == "basic.mp4":
        assert meta["source_has_audio"]
