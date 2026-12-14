"""Inspect (probe, devices) and frames tools through the in-memory client."""

from __future__ import annotations

import base64
import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from mcp import Client

from fast_mcp_gears import config, server

pytestmark = pytest.mark.anyio


def image(block) -> np.ndarray:
    assert block.type == "image" and block.mime_type == "image/jpeg"
    return cv2.imdecode(np.frombuffer(base64.b64decode(block.data), np.uint8), cv2.IMREAD_COLOR)


async def call(client, tool: str, **args):
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    return r


# --------------------------------------------------------------------------- probe_media


async def test_probe_summary_and_full(client, clip):
    clip("basic.mp4")
    m = (await call(client, "probe_media", source="basic.mp4")).structured_content
    meta = m["metadata"]
    assert meta["source_video_resolution"] == [320, 240] and meta["source_video_framerate"] == 30.0
    assert meta["source_has_audio"] and abs(meta["source_duration_sec"] - 2) < 0.1
    assert "source_streams" not in meta and "ffmpeg_binary_path" not in meta and m["warnings"] == []
    full = (await call(client, "probe_media", source="basic.mp4", detail="full")).structured_content
    assert [s["type"] for s in full["metadata"]["source_streams"]] == ["video", "audio"]


async def test_probe_warnings(client, clip):
    clip("interlaced.mp4"), clip("two_streams.mkv")
    w = (await call(client, "probe_media", source="interlaced.mp4")).structured_content["warnings"]
    assert any("deinterlace" in x for x in w)
    w = (await call(client, "probe_media", source="two_streams.mkv")).structured_content["warnings"]
    assert any("2 video streams" in x for x in w)


@pytest.mark.parametrize("src", ["../etc/passwd", "missing.mp4", "file:///etc/passwd", "http://127.0.0.1/x.mp4"])
async def test_probe_rejects_unsafe_sources(client, src):
    assert (await client.call_tool("probe_media", {"source": src})).is_error


async def test_list_capture_devices(client):
    d = (await call(client, "list_capture_devices")).structured_content
    assert isinstance(d["cameras"], list) and isinstance(d["monitors"], list)
    assert d["devices_allowed"] is False
    if d["monitors"]:
        assert d["monitors"][0]["index"] == 0


# --------------------------------------------------------------------------- grab_frame


async def test_grab_frame(client, clip):
    clip("basic.mp4")
    r = await call(client, "grab_frame", source="basic.mp4", at_sec=1.0)
    assert r.structured_content == {"at_sec": 1.0, "width": 320, "height": 240, "saved": None}
    assert image(r.content[0]).shape == (240, 320, 3)


async def test_grab_frame_resized_and_saved(client, clip, tmp_path):
    clip("basic.mp4")
    r = await call(client, "grab_frame", source="basic.mp4", max_dim=160, save_as="shots/f.png")
    assert image(r.content[0]).shape == (120, 160, 3)
    saved = r.structured_content["saved"]
    assert saved["uri"] == "fmm://outputs/shots/f.png" and saved["mime_type"] == "image/png"
    assert cv2.imread(saved["path"]).shape == (240, 320, 3)  # full size on disk


async def test_grab_frame_past_end_is_error(client, clip):
    clip("basic.mp4")
    r = await client.call_tool("grab_frame", {"source": "basic.mp4", "at_sec": 60})
    assert r.is_error and "past the end" in r.content[0].text


# --------------------------------------------------------------------------- extract_frames


async def test_extract_contact_sheet(client, clip):
    clip("basic.mp4")
    r = await call(client, "extract_frames", source="basic.mp4", count=4)
    assert r.structured_content["timestamps"] == [0.25, 0.75, 1.25, 1.75]
    assert [b.type for b in r.content] == ["image", "text"]
    sheet = image(r.content[0])
    assert sheet.shape[1] == 640 and sheet.shape[0] == 480  # 2x2 tiles of 320


async def test_extract_images_every_sec(client, clip):
    clip("basic.mp4")
    r = await call(client, "extract_frames", source="basic.mp4", every_sec=0.5, return_as="images", max_dim=100)
    assert r.structured_content["timestamps"] == [0.0, 0.5, 1.0, 1.5]
    images = [image(b) for b in r.content if b.type == "image"]
    assert len(images) == 4 and all(i.shape == (75, 100, 3) for i in images)


async def test_extract_files_with_links(client, clip):
    clip("basic.mp4")
    r = await call(client, "extract_frames", source="basic.mp4", timestamps=[1.5, 0.5], return_as="files")
    files = r.structured_content["files"]
    assert [Path(f["path"]).name for f in files] == ["00000.500.jpg", "00001.500.jpg"]
    assert all(Path(f["path"]).is_file() for f in files)
    assert [b.uri for b in r.content if b.type == "resource_link"] == [f["uri"] for f in files]


async def test_extract_limits(client, clip):
    clip("basic.mp4")
    r = await client.call_tool("extract_frames", {"source": "basic.mp4", "every_sec": 0.01})
    assert r.is_error and "limit" in r.content[0].text
    r = await client.call_tool("extract_frames", {"source": "basic.mp4", "count": 20, "return_as": "images"})
    assert r.is_error and "contact sheet" in r.content[0].text


# --------------------------------------------------------------------------- devices


async def test_device_tools_need_flag(client, env):
    names = {t.name for t in (await client.list_tools()).tools}
    assert not names & {"capture_screenshot", "capture_camera_snapshot"}
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert {"capture_screenshot", "capture_camera_snapshot"} <= names


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display")
async def test_capture_screenshot(env):
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await call(c, "capture_screenshot", region={"left": 0, "top": 0, "width": 200, "height": 100})
    assert r.structured_content == {"width": 200, "height": 100}
    assert image(r.content[0]).shape == (100, 200, 3)


@pytest.mark.skipif(not os.path.exists("/dev/video0"), reason="no camera")
async def test_capture_camera_snapshot(env):
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await call(c, "capture_camera_snapshot", device=0, warmup_frames=2)
    assert image(r.content[0]).ndim == 3


# --------------------------------------------------------------------------- a public HLS URL (opt-in)

HLS = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8"


@pytest.mark.skipif(os.environ.get("FMM_TEST_NETWORK") != "1", reason="set FMM_TEST_NETWORK=1")
async def test_public_hls_url(client):
    m = (await call(client, "probe_media", source=HLS)).structured_content["metadata"]
    assert m["source_video_resolution"][0] > 0
    r = await call(client, "grab_frame", source=HLS, at_sec=5, max_dim=320)
    assert image(r.content[0]).shape[1] == 320
    r = await call(client, "trim_video", source=HLS, output="hls_cut.mp4", start=2, end=4)
    assert r.structured_content["size_bytes"] > 0
