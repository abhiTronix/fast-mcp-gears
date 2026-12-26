"""The HTTP transport against a real server process: tokens, foreign
pages, jobs that outlive a connection.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import httpx2
import pytest
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client

from fast_mcp_gears import config
from tests.test_jobs import LONG, ffmpegs, until
from tests.test_live import PATTERN, call, close, duration, fails, free_port

pytestmark = [pytest.mark.anyio, pytest.mark.skipif(os.name == "nt", reason="POSIX signals")]

# some seconds of encoding
SLOW = {
    "source": "long.mp4",
    "filters": [{"op": "scale", "w": 1920, "h": 1440}],
    "background": True,
}
ALICE, BOB = "alice-0123456789abcdef", "bob-0123456789abcdef"


def status(url: str, **headers: str) -> int:
    """Of a POST that no MCP server accepts: 400 and 406 mean that it
    got past the guards.
    """
    request = urllib.request.Request(
        url, data=b"{}", headers={"content-type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


class Server:
    def __init__(self, media: Path, out: Path, **env: str):
        port = free_port()
        self.url, self.out = f"http://127.0.0.1:{port}/mcp", out
        clean = {k: v for k, v in os.environ.items() if not k.startswith("FMM_")}
        self.process = subprocess.Popen(
            [sys.executable, "-m", "fast_mcp_gears"],
            stdin=subprocess.DEVNULL,
            env={
                **clean,
                "FMM_ROOTS": str(media),
                "FMM_OUTPUT_DIR": str(out),
                "FMM_HTTP_PORT": str(port),
                "FMM_TOOLSETS": "edit,live",
                **env,
            },
        )
        end = time.monotonic() + 90
        while True:
            try:
                status(self.url)
                return
            except OSError:
                if self.process.poll() is not None or time.monotonic() > end:
                    self.process.kill()
                    raise AssertionError("the server did not start") from None
                time.sleep(0.2)

    def stop(self) -> int:
        self.process.send_signal(signal.SIGTERM)
        return self.process.wait(15)

    def client(self, token: str = "", mode: str = "auto") -> Client:
        http = httpx2.AsyncClient(
            headers={"authorization": f"Bearer {token}"} if token else {}, timeout=60
        )
        return Client(streamable_http_client(self.url, http_client=http), mode=mode)


@pytest.fixture(scope="module")
def http(tmp_path_factory, media_root):
    server = Server(media_root, tmp_path_factory.mktemp("http"), FMM_HTTP_TOKEN=f"{ALICE},{BOB}")
    yield server
    server.stop()


def test_settings(tmp_path):
    def load(**env: str) -> config.Settings:
        return config.load({"FMM_ROOTS": str(tmp_path), "PATH": os.environ["PATH"], **env})

    assert load().http_port is None
    assert load(FMM_HTTP_PORT="8000").http_port == 8000  # loopback works without a token
    with pytest.raises(ValueError, match="FMM_HTTP_TOKEN is required"):
        load(FMM_HTTP_PORT="8000", FMM_BIND_HOST="0.0.0.0")
    with pytest.raises(ValueError, match="16 characters"):
        load(FMM_HTTP_PORT="8000", FMM_HTTP_TOKEN="short")
    cfg = load(FMM_HTTP_PORT="8000", FMM_BIND_HOST="0.0.0.0", FMM_HTTP_TOKEN=f"{ALICE}, {BOB}")
    assert cfg.http_tokens == (ALICE, BOB) and ALICE not in repr(cfg)
    with pytest.raises(ValueError, match="<= 65535"):
        load(FMM_HTTP_PORT="80800")
    with pytest.raises(ValueError, match="FMM_SECRET_USER must be at least 8"):
        load(FMM_SECRET_USER="admin")
    assert load(FMM_ROOTS=f"{tmp_path}{os.pathsep} {tmp_path}").roots == (tmp_path.resolve(),) * 2
    assert load(FMM_REQUIRE_ROOTS="1").roots == (tmp_path.resolve(),)
    with pytest.raises(ValueError, match="Set the environment variable FMM_ROOTS"):
        load(FMM_REQUIRE_ROOTS="1", FMM_ROOTS="")


def test_token_and_origin(http):
    assert status(http.url) == 401
    assert status(http.url, authorization="Bearer wrong-0123456789abcdef") == 401
    token = f"Bearer {ALICE}"
    assert status(http.url, authorization=token) in (400, 406)
    assert status(http.url, authorization=token, origin="http://localhost:6274") in (400, 406)
    for origin in ("https://evil.example", "http://localhost.evil.example", "null", "http://[bad"):
        assert status(http.url, authorization=token, origin=origin) == 403


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_job_outlives_its_connection(http, clip, mode):
    clip("long.mp4")
    name = f"{mode}.mp4"
    async with http.client(ALICE, mode) as c:
        s = await call(c, "transcode_video", output=name, **SLOW)
        assert s["status"] in ("queued", "running")
    async with http.client(BOB, mode) as c:  # another user
        assert "Unknown or expired" in await fails(c, "get_session", session_id=s["session_id"])
        assert "Unknown or expired" in await fails(c, "close_session", session_id=s["session_id"])
        assert (await call(c, "list_sessions"))["sessions"] == []
        with pytest.raises(MCPError):
            await c.read_resource(f"fmm://sessions/{s['session_id']}")
    async with http.client(ALICE, mode) as c:
        assert s["session_id"] in [
            x["session_id"] for x in (await call(c, "list_sessions"))["sessions"]
        ]
        end = time.monotonic() + 60
        while (done := await call(c, "get_session", session_id=s["session_id"]))[
            "status"
        ] != "completed":
            assert time.monotonic() < end and done["status"] in ("queued", "running")
            await asyncio.sleep(0.2)
        await close(c, s)
    assert (http.out / name).stat().st_size == done["result"]["size_bytes"]


async def test_cancelled_call_stops_its_job(http):
    async with http.client(ALICE) as c:
        waiting = asyncio.create_task(c.call_tool("generate_test_video", LONG))
        await until(lambda: ffmpegs(http.out))
        waiting.cancel()
        await until(lambda: not ffmpegs(http.out) and not list(http.out.glob(".*")))


async def test_stop_finishes_files_and_names_are_checked_without_token(media_root, tmp_path, clip):
    clip("long.mp4")
    server = Server(media_root, tmp_path / "out")
    try:
        assert status(server.url, host="evil.example") == 403  # DNS rebinding
        assert status(server.url) in (400, 406)
        async with server.client() as c:
            s = await call(c, "open_source", source=PATTERN)
            await call(c, "start_recording", output="end.mp4", session_id=s["session_id"])
            await asyncio.sleep(1)
            await call(c, "transcode_video", output="cut.mp4", **SLOW)
        assert ffmpegs(server.out)  # nobody is connected, the work goes on
    finally:
        server.stop()
    assert not ffmpegs(server.out)
    assert [p.name for p in server.out.iterdir()] == ["end.mp4"]
    assert duration(server.out / "end.mp4") > 0.5
