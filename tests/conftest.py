"""Shared fixtures: lavfi-generated media (no binary fixtures in git)
and an in-memory MCP client.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from mcp import Client

from fast_mcp_gears import config, server

FFMPEG = config.resolve_ffmpeg()
_SRC = "testsrc2=size=320x240:rate=30:duration={d}"
_H264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]

# name -> ffmpeg args after `-y`; every clip is 2 s at 320x240 unless
# noted.
CLIPS: dict[str, list[str]] = {
    "basic.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=2),
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        *_H264,
        "-c:a",
        "aac",
        "-shortest",
    ],
    "long.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=20),
        "-f",
        "lavfi",
        "-i",
        "sine=duration=20",
        *_H264,
        "-c:a",
        "aac",
    ],
    "long120.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=120),
        *_H264,
    ],  # for jobs that are closed while running
    # 2 s of tone, 1 s of silence, 40 times
    "pauses.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=120),
        "-f",
        "lavfi",
        "-i",
        "aevalsrc='if(lt(mod(t,3),2),0.3*sin(2*PI*440*t),0)':s=48000:d=120",
        *_H264,
        "-c:a",
        "aac",
    ],
    # every third frame dropped: frame gaps alternate 2/30 s and 1/30 s
    "vfr.mkv": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=2),
        "-vf",
        "select='not(eq(mod(n,3),1))'",
        "-fps_mode",
        "vfr",
        *_H264,
    ],
    # 1 s of test pattern, then 1 s of black
    "black.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=1),
        "-f",
        "lavfi",
        "-i",
        "color=c=black:size=320x240:rate=30:duration=1",
        "-filter_complex",
        "[0:v][1:v]concat=n=2:v=1:a=0",
        *_H264,
    ],
    # synthetic camera shake: a 320x240 window wandering over a 400x300
    # source
    "shaky.mp4": [
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=400x300:rate=30:duration=2",
        "-vf",
        "crop=320:240:'40+30*sin(n*1.3)':'30+25*cos(n*1.7)'",
        *_H264,
    ],
    # dark grey, 5.0 to 5.4 s slightly brighter
    "quiet.mp4": [
        "-f",
        "lavfi",
        "-i",
        "color=0x202020:size=320x240:rate=30:duration=8",
        "-vf",
        "drawbox=color=0x343434:t=fill:enable='between(n,150,161)'",
        *_H264,
    ],
    # top-field-first interlaced, 30 frames/s from a 60 fps source
    "interlaced.mp4": [
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x240:rate=60:duration=2",
        "-vf",
        "interlace=scan=tff,setfield=tff",
        *_H264,
        "-flags",
        "+ildct+ilme",
    ],
    # a keyframe exactly every 15 frames
    "gop.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=2),
        *_H264,
        "-g",
        "15",
        "-keyint_min",
        "15",
        "-sc_threshold",
        "0",
    ],
    # 1 s of test pattern, then its last frame held for 1 s
    "frozen.mp4": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=1),
        "-vf",
        "tpad=stop_mode=clone:stop_duration=1",
        *_H264,
    ],
    "two_streams.mkv": [
        "-f",
        "lavfi",
        "-i",
        _SRC.format(d=2),
        "-f",
        "lavfi",
        "-i",
        "smptebars=size=320x240:rate=30:duration=2",
        "-map",
        "0:v",
        "-map",
        "1:v",
        *_H264,
    ],
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def media_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("media")


@pytest.fixture(scope="session")
def clip(media_root: Path) -> Callable[[str], Path]:
    """`clip("basic.mp4")` -> path of that lavfi clip, generated on
    first use.
    """

    def make(name: str) -> Path:
        path = media_root / name
        if not path.exists():
            cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *CLIPS[name], str(path)]
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, timeout=60)
        return path

    return make


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, media_root: Path, tmp_path: Path) -> pytest.MonkeyPatch:
    """Settings rooted at the media dir, writing to a per-test output
    dir. Tests may setenv more, then call
    `config.settings.cache_clear()`.
    """
    monkeypatch.setenv("FMM_ROOTS", str(media_root))
    monkeypatch.setenv("FMM_OUTPUT_DIR", str(tmp_path / "out"))
    for var in (
        "FMM_TOOLSETS",
        "FMM_ALLOW_PRIVATE_URLS",
        "FMM_ALLOW_DEVICES",
        "FMM_ALLOW_RAW_FFMPEG",
        "FMM_MAX_SYNC_SECONDS",
        "FMM_MAX_JOBS",
        "FMM_MAX_SESSIONS",
        "FMM_SESSION_TTL",
        "FMM_MAX_LIVE_SECONDS",
        "FMM_HTTP_PORT",
        "FMM_HTTP_TOKEN",
        "FMM_BIND_HOST",
    ):
        monkeypatch.delenv(var, raising=False)
    config.settings.cache_clear()
    yield monkeypatch
    config.settings.cache_clear()


@pytest.fixture
async def client(env: pytest.MonkeyPatch):
    async with Client(server.build()) as c:
        yield c
