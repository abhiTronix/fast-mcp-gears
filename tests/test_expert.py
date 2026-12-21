"""FFmpeg with the caller's own options."""

from __future__ import annotations

import base64

import cv2
import numpy as np
import pytest
from mcp import Client

from fast_mcp_gears import config, server
from tests.test_live import call, duration, fails

pytestmark = pytest.mark.anyio


@pytest.fixture
async def c(env, clip):
    clip("basic.mp4")
    env.setenv("FMM_TOOLSETS", "expert")
    env.setenv("FMM_ALLOW_RAW_FFMPEG", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as client:
        yield client


async def test_only_with_permission(env):
    env.setenv("FMM_TOOLSETS", "expert,inspect")
    config.settings.cache_clear()
    async with Client(server.build()) as client:
        assert not {"run_ffmpeg", "decode_custom"} & {
            t.name for t in (await client.list_tools()).tools
        }


async def test_run_ffmpeg(c, tmp_path):
    r = await call(
        c,
        "run_ffmpeg",
        inputs=[{"source": "basic.mp4", "options": ["-ss", "1"]}],
        options=["-vf", "hue=h=90,vflip", "-c:a", "copy"],
        output="x.mp4",
    )
    assert (
        r["result"]["file"]["path"].endswith("x.mp4")
        and 0.8 < duration(tmp_path / "out/x.mp4") < 1.2
    )
    assert "exists" in await fails(
        c, "run_ffmpeg", inputs=[{"source": "basic.mp4"}], options=[], output="x.mp4"
    )


async def test_log_is_the_result_without_output(c):
    r = await call(
        c, "run_ffmpeg", inputs=[{"source": "basic.mp4"}], options=["-af", "volumedetect", "-vn"]
    )
    assert r["result"]["file"] is None and "mean_volume" in r["result"]["log"]


async def test_refused_and_failing_options(c, tmp_path):
    basic = [{"source": "basic.mp4"}]
    assert "opens a file" in await fails(
        c, "run_ffmpeg", inputs=basic, options=["-vf", "movie=x"], output="y.mp4"
    )
    assert "opens a file" in await fails(c, "decode_custom", inputs=[], options=["-vf", "movie=x"])
    assert "needs a value" in await fails(
        c,
        "run_ffmpeg",
        inputs=[{"source": "basic.mp4", "options": ["-ss"]}],
        options=[],
        output="y.mp4",
    )
    assert "nosuch" in await fails(
        c, "run_ffmpeg", inputs=basic, options=["-vf", "nosuch"], output="y.mp4"
    )
    assert "outside" in await fails(
        c, "run_ffmpeg", inputs=[{"source": "/etc/passwd"}], options=[]
    )
    assert not (tmp_path / "out/y.mp4").exists()


async def test_decode_custom(c):
    r = await c.call_tool(
        "decode_custom",
        {
            "inputs": [{"source": "basic.mp4"}] * 2,
            "count": 2,
            "return_as": "images",
            "options": ["-filter_complex", "[0:v]hflip[a];[a][1:v]hstack,fps=4"],
        },
    )
    images = [x for x in r.content if x.type == "image"]
    assert r.structured_content["result"] == {"frames": 2} and len(images) == 2
    picture = cv2.imdecode(
        np.frombuffer(base64.b64decode(images[0].data), np.uint8), cv2.IMREAD_COLOR
    )
    assert picture.shape == (240, 640, 3)
