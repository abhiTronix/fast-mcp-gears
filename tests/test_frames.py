"""Inspect (probe, devices) and frames tools through the in-memory
client.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from fast_mcp_gears import config, server
from fast_mcp_gears.tools import frames, inspect
from fast_mcp_gears.tools.inspect import _display_available

pytestmark = pytest.mark.anyio


def image(block) -> np.ndarray:
    assert block.type == "image" and block.mime_type == "image/jpeg"
    return cv2.imdecode(np.frombuffer(base64.b64decode(block.data), np.uint8), cv2.IMREAD_COLOR)


async def call(client, tool: str, **args):
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    return r


# ---------------------------------------------------------- probe_media


async def test_probe_summary_and_full(client, clip):
    clip("basic.mp4")
    m = (await call(client, "probe_media", source="basic.mp4")).structured_content
    meta = m["metadata"]
    assert meta["source_video_resolution"] == [320, 240] and meta["source_video_framerate"] == 30.0
    assert meta["source_has_audio"] and abs(meta["source_duration_sec"] - 2) < 0.1
    assert (
        "source_streams" not in meta and "ffmpeg_binary_path" not in meta and m["warnings"] == []
    )
    full = (
        await call(client, "probe_media", source="basic.mp4", detail="full")
    ).structured_content
    assert [s["type"] for s in full["metadata"]["source_streams"]] == ["video", "audio"]


async def test_probe_warnings(client, clip):
    clip("interlaced.mp4"), clip("two_streams.mkv")
    w = (await call(client, "probe_media", source="interlaced.mp4")).structured_content["warnings"]
    assert any("deinterlace" in x for x in w)
    w = (await call(client, "probe_media", source="two_streams.mkv")).structured_content[
        "warnings"
    ]
    assert any("2 video streams" in x for x in w)


@pytest.mark.parametrize(
    "src", ["../etc/passwd", "missing.mp4", "file:///etc/passwd", "http://127.0.0.1/x.mp4"]
)
async def test_probe_rejects_unsafe_sources(client, src):
    assert (await client.call_tool("probe_media", {"source": src})).is_error


@pytest.mark.skipif(sys.platform != "linux", reason="v4l2-ctl is Linux only")
async def test_list_capture_devices_without_v4l2_ctl(client, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    if os.path.exists("/dev/video0"):
        assert "v4l-utils" in (await client.call_tool("list_capture_devices", {})).content[0].text
    else:
        assert (await call(client, "list_capture_devices")).structured_content["cameras"] == []


async def test_list_capture_devices(client):
    d = (await call(client, "list_capture_devices")).structured_content
    assert isinstance(d["cameras"], list) and isinstance(d["monitors"], list)
    assert d["devices_allowed"] is False
    if d["monitors"]:
        assert d["monitors"][0]["index"] == 0


def test_windows_cameras_leave_out_microphones(env, monkeypatch):
    listing = """[in#0 @ 0001] "FHD Camera" (video)
[in#0 @ 0001]   Alternative name "@device_pnp_x"
[in#0 @ 0001] "Microphone Array (Intel® Smart Sound)" (audio)
[in#0 @ 0001] "Capture Card" (audio, video)
"""
    monkeypatch.setattr(
        inspect.subprocess, "run", lambda *_, **__: SimpleNamespace(stderr=listing)
    )
    assert [(c.index, c.name) for c in inspect._windows_cameras()] == [
        (0, "FHD Camera"),
        (1, "Capture Card"),
    ]


def test_screengear_monitor_on_windows(monkeypatch):
    def output(left: int):
        desc = SimpleNamespace(DesktopCoordinates=SimpleNamespace(left=left, top=0))
        return SimpleNamespace(update_desc=lambda: None, desc=desc)

    def monitors(*lefts: int):
        found = [
            inspect.Monitor(index=i, left=left, top=0, width=1920, height=1080)
            for i, left in enumerate((min(lefts), *lefts))
        ]
        monkeypatch.setattr(inspect, "_monitors", lambda: found)

    # two GPUs, and an order that differs from the listing's
    factory = SimpleNamespace(outputs=[[output(1920), output(0)], [output(-1920)]])
    monkeypatch.setitem(sys.modules, "dxcam", SimpleNamespace(__factory=factory))
    monkeypatch.setattr(sys, "platform", "win32")
    monitors(0, 1920, -1920)
    assert [inspect.screengear_monitor(i) for i in (1, 2, 3)] == [(0, 1), (0, 0), (1, 0)]
    assert inspect.screengear_monitor(None) == (0, 1)
    for bad in (0, 4):
        with pytest.raises(ToolError, match="from 1 to 3"):
            inspect.screengear_monitor(bad)
    monitors(0)
    assert inspect.screengear_monitor(0) == (0, 1)
    monkeypatch.setattr(sys, "platform", "linux")
    assert inspect.screengear_monitor(0) == 0


# ----------------------------------------------------------- grab_frame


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


# ------------------------------------------------------- extract_frames


async def test_extract_contact_sheet(client, clip):
    clip("basic.mp4")
    r = await call(client, "extract_frames", source="basic.mp4", count=4)
    assert r.structured_content["timestamps"] == [0.25, 0.75, 1.25, 1.75]
    assert [b.type for b in r.content] == ["image", "text"]
    sheet = image(r.content[0])
    assert sheet.shape[1] == 640 and sheet.shape[0] == 480  # 2x2 tiles of 320


async def test_extract_images_every_sec(client, clip):
    clip("basic.mp4")
    r = await call(
        client,
        "extract_frames",
        source="basic.mp4",
        every_sec=0.5,
        return_as="images",
        max_dim=100,
    )
    assert r.structured_content["timestamps"] == [0.0, 0.5, 1.0, 1.5]
    images = [image(b) for b in r.content if b.type == "image"]
    assert len(images) == 4 and all(i.shape == (75, 100, 3) for i in images)


async def test_extract_files_with_links(client, clip):
    clip("basic.mp4")
    r = await call(
        client, "extract_frames", source="basic.mp4", timestamps=[1.5, 0.5], return_as="files"
    )
    files = r.structured_content["files"]
    assert [Path(f["path"]).name for f in files] == ["00000.500.jpg", "00001.500.jpg"]
    assert all(Path(f["path"]).is_file() for f in files)
    assert [b.uri for b in r.content if b.type == "resource_link"] == [f["uri"] for f in files]


async def test_extract_limits(client, clip):
    clip("basic.mp4")
    r = await client.call_tool("extract_frames", {"source": "basic.mp4", "every_sec": 0.01})
    assert r.is_error and "limit" in r.content[0].text
    r = await client.call_tool(
        "extract_frames", {"source": "basic.mp4", "count": 20, "return_as": "images"}
    )
    assert r.is_error and "contact sheet" in r.content[0].text


# -------------------------------------------------------------- devices


async def test_device_tools_need_flag(client, env):
    names = {t.name for t in (await client.list_tools()).tools}
    assert not names & {"capture_screenshot", "capture_camera_snapshot"}
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert {"capture_screenshot", "capture_camera_snapshot"} <= names


@pytest.mark.skipif(not _display_available(), reason="no display")
async def test_capture_screenshot(env):
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await call(
            c,
            "capture_screenshot",
            monitor=1,
            region={"left": 0, "top": 0, "width": 200, "height": 100},
        )
    assert r.structured_content == {"width": 200, "height": 100}
    assert image(r.content[0]).shape == (100, 200, 3)


@pytest.mark.skipif(not os.path.exists("/dev/video0"), reason="no camera")
async def test_capture_camera_snapshot(env):
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await call(c, "capture_camera_snapshot", device=0, warmup_frames=2)
    assert image(r.content[0]).ndim == 3


# -------------------------------------------- a public HLS URL (opt-in)

HLS = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8"


@pytest.mark.skipif(os.environ.get("FMM_TEST_NETWORK") != "1", reason="set FMM_TEST_NETWORK=1")
async def test_public_hls_url(client):
    m = (await call(client, "probe_media", source=HLS)).structured_content["metadata"]
    assert m["source_video_resolution"][0] > 0
    r = await call(client, "grab_frame", source=HLS, at_sec=5, max_dim=320)
    assert image(r.content[0]).shape[1] == 320
    r = await call(client, "trim_video", source=HLS, output="hls_cut.mp4", start=2, end=4)
    assert r.structured_content["result"]["size_bytes"] > 0


async def test_extract_keyframes(client, clip, env):
    clip("gop.mp4")
    r = await client.call_tool("extract_keyframes", {"source": "gop.mp4"})
    assert not r.is_error, r.content[0].text
    assert (
        r.structured_content["timestamps"] == [0, 0.5, 1.0, 1.5] and r.content[0].type == "image"
    )
    r = await client.call_tool(
        "extract_keyframes", {"source": "gop.mp4", "start": 0.5, "limit": 2, "return_as": "files"}
    )
    assert (
        r.structured_content["timestamps"] == [0.5, 1.0]
        and len(r.structured_content["files"]) == 2
    )


async def test_frame_timeline_pages_cover_every_frame_once(client, clip):
    clip("vfr.mkv")
    seen, start = [], 0
    while start is not None:
        r = await client.call_tool(
            "frame_timeline", {"source": "vfr.mkv", "start": start, "limit": 15}
        )
        assert not r.is_error, r.content[0].text
        seen += [round(f["pts_time"], 3) for f in r.structured_content["frames"]]
        start = r.structured_content["next_start"]
    assert len(seen) == 40 and seen == sorted(set(seen)) and seen[:3] == [0, 0.067, 0.1]
    r = await client.call_tool("frame_timeline", {"source": "vfr.mkv", "start": 0.5, "end": 0.7})
    assert [round(f["pts_time"], 3) for f in r.structured_content["frames"]] == [
        0.5,
        0.567,
        0.6,
        0.667,
    ]


async def analyze(client, **args) -> dict:
    r = await client.call_tool("analyze_video", args)
    assert not r.is_error, r.content[0].text
    return r.structured_content["result"]


async def test_analyze_scenes_and_black(client, clip):
    clip("black.mp4")
    a = await analyze(client, source="black.mp4")
    assert (
        a["scenes"] == [{"start": 0, "end": 1}, {"start": 1, "end": 2}] and a["scene_count"] == 2
    )
    assert a["black"] == [{"start": 1, "end": 2}] and a["frozen"] == []
    assert a["frames"] == 60 and a["duration_sec"] == 2 and a["vfr"]["is_vfr"] is False


async def test_analyze_frozen_vfr_gop(client, clip):
    for name in ("frozen.mp4", "vfr.mkv", "gop.mp4"):
        clip(name)
    a = await analyze(client, source="frozen.mp4", checks=["frozen"])
    assert len(a["frozen"]) == 1 and a["scenes"] is None and a["gop"] is None
    assert abs(a["frozen"][0]["start"] - 1) < 0.05 and abs(a["frozen"][0]["end"] - 2) < 0.05
    v = (await analyze(client, source="vfr.mkv"))["vfr"]
    assert (
        v["is_vfr"]
        and abs(v["min_interval"] - 1 / 30) < 0.002
        and abs(v["max_interval"] - 2 / 30) < 0.002
    )
    g = (await analyze(client, source="gop.mp4", checks=["gop"]))["gop"]
    assert (g["keyframes"], g["min_length"], g["max_length"]) == (4, 15, 15)
    assert g["i_frames"] + g["p_frames"] + g["b_frames"] == 60 and g["p_frames"] > 0


async def test_analyze_sample_fps(client, clip):
    clip("black.mp4")
    a = await analyze(client, source="black.mp4", sample_fps=10)
    assert a["frames"] == 20 and a["scene_count"] == 2 and a["vfr"] is None
    r = await client.call_tool(
        "analyze_video", {"source": "black.mp4", "sample_fps": 10, "checks": ["gop"]}
    )
    assert r.is_error and "every frame" in r.content[0].text


async def test_storyboard(client, clip):
    clip("black.mp4")
    r = await client.call_tool("storyboard", {"source": "black.mp4", "max_tiles": 4})
    assert not r.is_error, r.content[0].text
    s = r.structured_content["result"]
    assert s["scene_count"] == 2 and s["tiles"] == [0.5, 1.5] and r.content[0].type == "image"


async def test_storyboard_short_scene(client, clip):
    # the cuts around the brighter 0.4 s are below the scene threshold
    clip("quiet.mp4")
    r = await client.call_tool("storyboard", {"source": "quiet.mp4", "max_tiles": 4})
    s = r.structured_content["result"]
    assert s["scene_count"] == 1 and s["skipped"] == []
    assert any(5 <= t < 5.4 for t in s["tiles"])
    r = await client.call_tool("storyboard", {"source": "quiet.mp4", "max_tiles": 1})
    s = r.structured_content["result"]
    assert s["tiles"] == [4]
    assert s["skipped"] == [{"start": 5, "end": 5.4}, {"start": 5.4, "end": 8}]


async def test_storyboard_ignores_camera_shake(client, clip):
    clip("shaky.mp4")
    r = await client.call_tool(
        "storyboard", {"source": "shaky.mp4", "max_tiles": 1, "scene_threshold": 0.9}
    )
    s = r.structured_content["result"]
    assert s["scene_count"] == 1 and s["skipped"] == []


def test_storyboard_tiles():
    span = frames.Span
    many = [span(start=i, end=i + 1) for i in range(100)]
    tiles = frames._tiles(many, 5)
    assert [n for n, _ in tiles] == [1, 26, 51, 75, 100] and frames._tiles(many, 1) == [(1, 0.5)]
    uneven = frames._tiles([span(start=0, end=30), span(start=30, end=40)], 4)
    assert uneven == [(1, 5), (1, 15), (1, 25), (2, 35)]
    assert frames._tiles([span(start=0, end=0.5)], 9) == [(1, 0.25)]
