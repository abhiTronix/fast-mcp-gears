"""Edit tools (one FFmpeg process each) through the in-memory client; outputs checked with Sourcer."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from deffcode import Sourcer
from mcp import Client

from fast_mcp_gears import config, server

from .conftest import FFMPEG

pytestmark = pytest.mark.anyio


def probe(path: str) -> dict:
    return Sourcer(path, custom_ffmpeg=FFMPEG).probe_stream().retrieve_metadata()


async def made(client, tool: str, **args) -> dict:
    """Call an edit tool, check its result shape, return the probed output."""
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    f = r.structured_content
    assert Path(f["path"]).is_file() and f["size_bytes"] == Path(f["path"]).stat().st_size
    assert r.content[0].type == "resource_link" and r.content[0].uri == f["uri"]
    return f


async def test_trim_copy_and_accurate(client, clip):
    clip("basic.mp4")
    f = await made(client, "trim_video", source="basic.mp4", output="cut.mp4", start=0.5, end=1.5)
    assert f["uri"] == "fmm://outputs/cut.mp4" and f["mime_type"] == "video/mp4"
    m = probe(f["path"])
    assert m["source_has_audio"] and 0.9 <= m["source_duration_sec"] <= 1.6  # keyframe cut
    f = await made(client, "trim_video", source="basic.mp4", output="exact.mp4", start=0.5, end=1.5, accurate=True)
    assert abs(probe(f["path"])["source_duration_sec"] - 1.0) < 0.1


async def test_trim_rejects_bad_range(client, clip):
    clip("basic.mp4")
    r = await client.call_tool("trim_video", {"source": "basic.mp4", "output": "x.mp4", "start": 2, "end": 1})
    assert r.is_error and "greater than start" in r.content[0].text


async def test_video_to_gif(client, clip):
    clip("basic.mp4")
    f = await made(client, "video_to_gif", source="basic.mp4", output="a.gif", end=1, fps=10, width=160)
    assert Path(f["path"]).read_bytes()[:6] == b"GIF89a"
    assert probe(f["path"])["source_video_resolution"] == [160, 120]


@pytest.mark.parametrize("pattern", ["testsrc2", "smptebars", "mandelbrot", "life", "sierpinski", "gradients"])
async def test_generate_test_video(client, pattern):
    f = await made(client, "generate_test_video", output=f"{pattern}.mp4", pattern=pattern, duration=1,
                   width=320, height=240, fps=15, with_audio=pattern == "testsrc2")
    m = probe(f["path"])
    assert m["source_video_resolution"] == [320, 240] and m["source_video_framerate"] == 15.0
    assert m["source_has_audio"] == (pattern == "testsrc2")


async def test_extract_audio(client, clip):
    clip("basic.mp4")
    f = await made(client, "extract_audio", source="basic.mp4", output="a.m4a")
    m = probe(f["path"])
    assert m["source_has_audio"] and not m["source_has_video"]
    f = await made(client, "extract_audio", source="basic.mp4", output="a.wav", codec="wav")
    assert f["mime_type"] in ("audio/x-wav", "audio/wav")


async def test_extract_audio_without_audio_fails_cleanly(client, clip, env):
    clip("vfr.mkv")  # video only
    r = await client.call_tool("extract_audio", {"source": "vfr.mkv", "output": "none.m4a"})
    assert r.is_error and "FFmpeg failed" in r.content[0].text
    assert not (config.settings().output_dir / "none.m4a").exists()  # no partial file left


async def test_replace_audio(client, clip):
    clip("vfr.mkv"), clip("basic.mp4")
    f = await made(client, "replace_audio", video="vfr.mkv", audio="basic.mp4", output="r.mp4", offset_sec=0.25)
    m = probe(f["path"])
    assert m["source_has_video"] and m["source_has_audio"]


@pytest.fixture(scope="session")
def stills(media_root: Path) -> Path:
    folder = media_root / "stills"
    folder.mkdir(exist_ok=True)
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=size=160x120:rate=10,scale=161:121", "-frames:v", "10", str(folder / "img_%03d.png")],
                   check=True, stdin=subprocess.DEVNULL)
    return folder


@pytest.mark.parametrize("pattern", ["stills/img_%03d.png", "stills/*.png"])
async def test_images_to_video_sequence(client, stills, pattern):
    f = await made(client, "images_to_video", pattern=pattern, output="seq.mp4", fps=10)
    m = probe(f["path"])
    assert m["source_video_resolution"] == [162, 122]  # odd size padded to even
    assert m["approx_video_nframes"] == 10


async def test_images_to_video_single_with_filters(client, stills):
    f = await made(client, "images_to_video", pattern="stills/img_001.png", output="still.mp4", fps=5,
                   duration=2, filters=[{"op": "scale", "w": 80, "h": 60}, {"op": "grayscale"}])
    m = probe(f["path"])
    assert m["source_video_resolution"] == [80, 60] and abs(m["source_duration_sec"] - 2) < 0.3


@pytest.mark.parametrize("pattern", ["../*.png", "*/img_%03d.png", "stills/none_*.png"])
async def test_images_to_video_rejects(client, stills, pattern):
    assert (await client.call_tool("images_to_video", {"pattern": pattern, "output": "x.mp4"})).is_error


async def test_overwrite_and_sandbox(client, clip):
    clip("basic.mp4")
    args = {"source": "basic.mp4", "output": "o.m4a"}
    await made(client, "extract_audio", **args)
    r = await client.call_tool("extract_audio", args)
    assert r.is_error and "overwrite" in r.content[0].text
    await made(client, "extract_audio", **args, overwrite=True)
    r = await client.call_tool("extract_audio", {"source": "basic.mp4", "output": "../escape.m4a"})
    assert r.is_error and "output directory" in r.content[0].text


async def test_timeout_stops_ffmpeg_and_removes_output(env):
    env.setenv("FMM_MAX_SYNC_SECONDS", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await c.call_tool("generate_test_video", {
            "output": "long.mp4", "duration": 600, "width": 1920, "height": 1080})
    assert r.is_error and "timed out" in r.content[0].text
    assert not (config.settings().output_dir / "long.mp4").exists()
