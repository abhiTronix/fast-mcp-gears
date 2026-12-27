"""Live sessions and web servers: open, read, record, monitor, restream,
live DASH/HLS, preview, cleanup.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest
from mcp import Client, MCPError
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import TypeAdapter, ValidationError
from vidgear.gears import PiGear
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from fast_mcp_gears import config, jobs, server
from fast_mcp_gears.tools import live, serve
from fast_mcp_gears.tools.inspect import _display_available
from tests.conftest import FFMPEG
from tests.test_jobs import ffmpegs, until

pytestmark = pytest.mark.anyio

KEY = "sk_live_TOPSECRET42"
PATTERN = {"pattern": "testsrc2", "width": 320, "height": 240}


@pytest.fixture
async def c(env):
    env.setenv("FMM_TOOLSETS", "inspect,live,serve")
    env.setenv("FMM_ALLOW_PRIVATE_URLS", "1")
    env.setenv("FMM_SECRET_TEST", KEY)
    config.settings.cache_clear()
    async with Client(server.build()) as client:
        yield client
    assert not jobs.all_jobs()


async def call(client: Client, tool: str, **args) -> dict:
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    assert KEY not in str(r)
    return r.structured_content


async def fails(client: Client, tool: str, **args) -> str:
    r = await client.call_tool(tool, args)
    assert r.is_error, r.structured_content
    assert KEY not in str(r)
    return r.content[0].text


async def close(client: Client, session: dict) -> dict:
    return await call(client, "close_session", session_id=session["session_id"])


def probe(path: str | Path) -> str:
    return subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True
    ).stderr


def duration(path: str | Path) -> float:
    run = subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v",
            "-f",
            "null",
            "-progress",
            "-",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return (
        int([x for x in run.stdout.splitlines() if x.startswith("out_time_us=")][-1].split("=")[1])
        / 1e6
    )


def get(url: str, **headers: str) -> tuple[bytes, dict[str, str]]:
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as r:
        return r.read(), {k.lower(): v for k, v in r.headers.items()}


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


async def test_tools_and_prompt_are_registered(c):
    tools = {t.name: t for t in (await c.list_tools()).tools}
    assert {
        "open_source",
        "read_frames",
        "start_recording",
        "monitor_stream",
        "start_restream",
        "start_live_adaptive_stream",
        "serve_directory",
        "start_preview_server",
        "start_webrtc_server",
    } <= set(tools)
    assert not {"record_screen", "start_virtual_camera"} & set(
        tools
    )  # only with FMM_ALLOW_DEVICES
    assert all(t.output_schema and t.description for t in tools.values())
    text = (
        (await c.get_prompt("go_live", {"source": "a", "destination": "b"}))
        .messages[0]
        .content.text
    )
    assert "start_restream" in text and "confirm" in text


async def test_open_read_and_close(c):
    s = await call(c, "open_source", source=PATTERN, resolution="160x120", fps=20)
    assert s["status"] == "running" and s["result"]["width"] == 160 and s["result"]["fps"] == 20
    r = await c.call_tool(
        "read_frames", {"session_id": s["session_id"], "count": 3, "interval_ms": 300}
    )
    assert r.content[0].type == "image" and len(r.structured_content["at_sec"]) == 3
    assert np.diff(r.structured_content["at_sec"]).min() >= 0.29
    r = await c.call_tool(
        "read_frames",
        {"session_id": s["session_id"], "count": 2, "interval_ms": 300, "return_as": "images"},
    )
    a, b = (x.data for x in r.content if x.type == "image")
    assert a != b  # the picture moves
    live_now = (await call(c, "get_session", session_id=s["session_id"]))["result"]
    assert (
        live_now["frames"] > 10 and 14 < live_now["measured_fps"] < 32
    )  # includes the catch-up at the start
    assert (await close(c, s))["status"] == "completed"
    assert "Unknown or expired" in await fails(c, "read_frames", session_id=s["session_id"])


@pytest.mark.parametrize("mode", ["kalman", "asw"])
async def test_open_file_stabilized_ends_by_itself(c, clip, mode):
    clip("shaky.mp4")
    s = await call(c, "open_source", source="shaky.mp4", stabilize=mode)
    await until(lambda: jobs.get(s["session_id"]).done)
    done = await call(c, "get_session", session_id=s["session_id"])
    assert done["status"] == "completed" and done["result"]["frames"] >= (
        55 if mode == "kalman" else 34
    )
    assert 1.5 < done["elapsed_sec"] < 8  # real time, not as fast as possible
    assert "has ended" in await fails(c, "read_frames", session_id=s["session_id"])


async def test_bad_sources_and_arguments(c, clip):
    clip("basic.mp4")
    assert "outside the allowed roots" in await fails(c, "open_source", source="/etc/passwd")
    for device in ({"camera": 0}, {"screen": 1}):
        assert "FMM_ALLOW_DEVICES" in await fails(c, "open_source", source=device)
    await fails(c, "open_source", source={"pattern": "movie=/etc/passwd"})
    await fails(c, "open_source", source={"pattern": "testsrc2", "width": 320, "graph": "x"})
    dead = f"http://127.0.0.1:{free_port()}/x.m3u8"
    await fails(c, "open_source", source=dead)
    assert "either source or session_id" in await fails(c, "start_recording", output="x.mp4")
    assert "either source or session_id" in await fails(
        c, "start_recording", output="x.mp4", source="basic.mp4", session_id="y"
    )
    assert "FMM_ALLOW_DEVICES" in await fails(
        c, "start_recording", output="x.mp4", source="basic.mp4", microphone="default"
    )
    await fails(
        c, "start_recording", output="x.mp4", source="basic.mp4", microphone="tee:0,'|touch x',raw"
    )
    assert "not a folder in the output" in await fails(c, "serve_directory", directory="../..")
    assert not jobs.all_jobs()


async def test_record_session_and_lasting_length(c):
    s = await call(c, "open_source", source=PATTERN)
    rec = await call(c, "start_recording", output="live.mp4", session_id=s["session_id"])
    out = config.settings().output_dir
    assert rec["status"] == "running" and not (out / "live.mp4").exists()
    await asyncio.sleep(3)
    done = await close(c, rec)
    assert done["status"] == "completed" and done["result"]["path"] == str(out / "live.mp4")
    assert abs(duration(out / "live.mp4") - done["elapsed_sec"]) < 1
    # a limit ends it by itself; closing the source ends a recording and
    # keeps its file
    timed = await call(
        c, "start_recording", output="timed.mkv", session_id=s["session_id"], max_duration=1
    )
    await until(lambda: jobs.get(timed["session_id"]).done)
    assert 0.8 < duration(out / "timed.mkv") < 1.3
    rec = await call(c, "start_recording", output="cut.mp4", session_id=s["session_id"])
    await asyncio.sleep(1)
    await close(c, s)
    await until(lambda: jobs.get(rec["session_id"]).done)
    assert jobs.get(rec["session_id"]).status == "completed" and duration(out / "cut.mp4") > 0.5
    assert not ffmpegs(out)


async def test_record_source_copies_with_audio(c, clip):
    clip("basic.mp4")
    rec = await call(c, "start_recording", output="copy.mkv", source="basic.mp4", max_duration=1)
    await until(lambda: jobs.get(rec["session_id"]).done)
    info = probe(config.settings().output_dir / "copy.mkv")
    assert "h264" in info and "aac" in info
    assert "already exists" in await fails(
        c, "start_recording", output="copy.mkv", source="basic.mp4"
    )


async def test_monitor_stream(c, clip):
    clip("long.mp4")
    clip("black.mp4")
    r = await c.call_tool("monitor_stream", {"source": "long.mp4", "duration_sec": 5})
    h = r.structured_content["result"]
    assert not r.is_error and r.content[0].type == "image"
    assert (
        h["healthy"]
        and h["frames"] > 130
        and 28 < h["measured_fps"] < 33
        and h["watched_sec"] == 5
    ), h
    h = (await call(c, "monitor_stream", source="black.mp4", duration_sec=5))["result"]
    (black,) = h["black"]  # its second half; the start of a source is seen a little late
    assert (
        not h["healthy"]
        and 0.3 < black["start"] < 1.3
        and 0.7 < black["end"] - black["start"] < 1.3
    ), h


async def test_monitor_sees_stall_and_reconnect(c):
    """An MPEG-TS server that sends 2 s of video, pauses, sends more,
    hangs up, and accepts again.
    """
    ts = subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-g",
            "15",
            "-f",
            "mpegts",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.0 200 OK\r\nContent-Type: video/mp2t\r\n\r\n" + ts[: len(ts) // 2])
        await writer.drain()
        await asyncio.sleep(3.5)
        writer.write(ts[len(ts) // 2 :])
        writer.close()

    async with await asyncio.start_server(serve, "127.0.0.1", 0) as srv:
        url = f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}/live.ts"
        h = (await call(c, "monitor_stream", source=url, duration_sec=9))["result"]
    assert h["reconnects"] >= 1 and h["stalls"] and not h["healthy"], h


def test_monitor_without_frames_fails_cleanly(monkeypatch):
    """A source that opens but ends before its first frame is a clear
    error, not an IndexError.
    """

    class Empty:
        framerate, metadata = 25.0, {"source_duration_sec": 1.0}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, timeout=None):
            return None

    monkeypatch.setattr(live, "decoder", lambda *a, **k: Empty())
    with pytest.raises(ToolError, match="No frame arrived in 1 s"):
        live._monitor(jobs.Job("monitor_stream", lambda job: None), "empty", [], 1, 1)


async def test_live_hls_is_served_and_playable(c):
    s = await call(c, "open_source", source=PATTERN)
    hls = await call(
        c,
        "start_live_adaptive_stream",
        output_dir="hls",
        session_id=s["session_id"],
        segment_sec=1,
        ladder=[{"resolution": "160x120", "video_bitrate": "100k"}],
    )
    web = await call(c, "serve_directory", directory="hls")
    (manifest,) = web["result"]["manifests"]
    body, headers = await asyncio.to_thread(get, manifest, Origin="https://player.example")
    assert b"160x120" in body
    assert headers["access-control-allow-origin"] == "*" and headers["cache-control"] == "no-cache"
    # still live: a player gets frames now, and more segments follow
    s2 = await call(c, "open_source", source=manifest)
    assert s2["result"]["width"] in (160, 320)
    assert (await close(c, s2))["status"] == "completed"
    for path in ("", "../", "%2e%2e/"):
        with pytest.raises(urllib.error.HTTPError):
            await asyncio.to_thread(get, web["result"]["url"] + path)
    base = web["result"]["url"].rsplit("/", 2)[0]
    with pytest.raises(urllib.error.HTTPError) as e:  # nothing without the token
        await asyncio.to_thread(get, f"{base}/master.m3u8")
    assert e.value.code == 404
    with pytest.raises(urllib.error.HTTPError) as e:  # DNS rebinding
        await asyncio.to_thread(get, manifest, Host="evil.example")
    assert e.value.code == 403
    assert (await close(c, web))["status"] == "completed"
    with pytest.raises(urllib.error.URLError) as e:  # not an HTTPError: nothing listens any more
        await asyncio.to_thread(get, manifest)
    assert isinstance(e.value.reason, ConnectionRefusedError), e.value
    assert (await close(c, hls))["status"] == "completed"
    assert "ENDLIST" in next(config.settings().output_dir.glob("hls/stream_0.m3u8")).read_text()
    await close(c, s)
    assert not ffmpegs(config.settings().output_dir)


async def test_live_dash_from_file_keeps_audio(c, clip):
    src = clip("long.mp4")
    s = await call(
        c,
        "start_live_adaptive_stream",
        output_dir="dash",
        source=src.name,
        format="dash",
        segment_sec=1,
    )
    assert s["status"] == "running" and s["elapsed_sec"] < 15
    manifest = Path(s["result"]["manifest"]).read_text()
    assert 'type="dynamic"' in manifest and "audio" in manifest
    assert (await close(c, s))["status"] == "completed"
    assert not ffmpegs(config.settings().output_dir)
    assert "is a directory" in await fails(
        c, "start_live_adaptive_stream", output_dir="dash", source=src.name
    )


async def test_restream_to_listener_and_key_never_shown(c, clip):
    clip("basic.mp4")
    s = await call(c, "open_source", source=PATTERN)
    clip("vfr.mkv")  # no sound
    for source in (
        {"source": "basic.mp4"},
        {"source": "basic.mp4", "video_codec": "copy"},
        {"source": "vfr.mkv"},
        {"session_id": s["session_id"], "max_duration": 4},
    ):
        port, got = free_port(), config.settings().output_dir / f"got{free_port()}.mkv"
        sink = subprocess.Popen(
            [
                FFMPEG,
                "-v",
                "error",
                "-y",
                "-listen",
                "1",
                "-i",
                f"rtmp://127.0.0.1:{port}/live/{KEY}",
                "-c",
                "copy",
                str(got),
            ]
        )
        try:
            end = time.monotonic() + 15
            while (
                r := await c.call_tool(
                    "start_restream",
                    {  # until the listener is up
                        "url": f"rtmp://127.0.0.1:{port}/live",
                        "stream_key_ref": "TEST",
                        **source,
                    },
                )
            ).is_error:
                assert time.monotonic() < end and KEY not in str(r), r.content[0].text
                await asyncio.sleep(0.3)
            assert KEY not in str(r)
            r = r.structured_content
            assert r["result"]["url"].endswith("/live")
            await until(lambda sid=r["session_id"]: jobs.get(sid).done, 15)
            assert jobs.get(r["session_id"]).status == "completed", jobs.get(r["session_id"]).error
            sink.wait(10)
        finally:
            sink.kill()
        info = probe(got)
        assert "h264" in info and "aac" in info and duration(got) > 1.5
    dead = f"rtmp://127.0.0.1:{free_port()}/live"
    for source in ({"source": "basic.mp4"}, {"session_id": s["session_id"]}):
        said = await fails(c, "start_restream", url=dead, stream_key_ref="TEST", **source)
        assert "refused" in said or "Error number -138" in said  # Windows: timed out
    assert "Known: ['TEST']" in await fails(
        c, "start_restream", url=dead, stream_key_ref="NOPE", source="basic.mp4"
    )
    for bad in ("http://127.0.0.1/x", "file:///tmp/x", "rtmp://{key}.example/x"):
        await fails(c, "start_restream", url=bad, stream_key_ref="TEST", source="basic.mp4")


@pytest.mark.skipif(
    "FMM_TEST_MEDIAMTX" not in os.environ, reason="needs a mediamtx server; set its host"
)
@pytest.mark.parametrize(
    "push",
    ["rtmp://{host}:1935", "rtsp://{host}:8554", "srt://{host}:8890?streamid=publish:{key}"],
)
async def test_restream_through_mediamtx(c, push):
    host = os.environ["FMM_TEST_MEDIAMTX"]
    s = await call(c, "open_source", source=PATTERN)
    r = await call(
        c,
        "start_restream",
        session_id=s["session_id"],
        stream_key_ref="TEST",
        url=push.replace("{host}", host),
    )
    r2 = await c.call_tool(
        "monitor_stream",
        {"source": f"rtsp://{host}:8554/{KEY}", "duration_sec": 6, "stall_sec": 2},
    )
    assert not r2.is_error, r2.content
    h = r2.structured_content["result"]
    assert h["frames"] > 120 and not h["stalls"] and not h["reconnects"], h
    assert (await close(c, r))["status"] == "completed"
    await close(c, s)


async def test_preview_session_for_many_viewers(c):
    s = await call(c, "open_source", source=PATTERN)
    p = await call(c, "start_preview_server", session_id=s["session_id"], max_dim=160)

    def watch() -> list[bytes]:
        with urllib.request.urlopen(p["result"]["video_url"], timeout=10) as r:
            return r.read(60_000).split(b"--frame\r\nContent-Type:image/jpeg\r\n\r\n")[1:-1]

    page, _ = await asyncio.to_thread(get, p["result"]["url"])
    assert b'data-mode="mjpeg"' in page
    for jpegs in await asyncio.gather(*(asyncio.to_thread(watch) for _ in range(3))):
        frame = cv2.imdecode(np.frombuffer(jpegs[0], np.uint8), cv2.IMREAD_COLOR)
        assert frame.shape == (120, 160, 3) and len(set(jpegs)) > 3
    start = time.monotonic()
    assert (await close(c, p))["status"] == "completed" and time.monotonic() - start < 8
    await close(c, s)


async def test_preview_h264_over_websocket(c, clip):
    src = clip("long.mp4")
    p = await call(c, "start_preview_server", source=src.name, mode="h264")
    assert p["result"]["mode"] == "h264"
    ws, own = p["result"]["url"].replace("http", "ws") + "ws/video", p["result"]["url"].rstrip("/")
    with pytest.raises(InvalidStatus):  # another site's page must not read the picture
        async with connect(ws, origin="https://evil.example"):
            pass
    async with connect(ws, origin=own) as viewer:
        assert (await asyncio.wait_for(viewer.recv(), 15)).startswith((b"\0\0\0\1", b"\0\0\1"))
    assert (await close(c, p))["status"] == "completed"
    s = await call(c, "open_source", source=PATTERN)
    assert "needs source" in await fails(
        c, "start_preview_server", session_id=s["session_id"], mode="h264"
    )
    await close(c, s)


def post(url: str, body: dict, **headers: str) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url, json.dumps(body).encode(), {"content-type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


async def test_refused_request_is_read():
    """Windows often resets a connection whose request body is unread,
    and the 403 goes with it.
    """
    body = [{"type": "http.request", "body": b"a", "more_body": True}]
    body.append({"type": "http.request", "body": b"b"})
    sent = []

    async def receive():
        return body.pop(0)

    async def send(message):
        sent.append(message)

    headers = [(b"host", b"127.0.0.1:8000"), (b"origin", b"http://evil.example")]
    scope = {"type": "http", "method": "POST", "headers": headers}
    await serve._Guard(None, lambda: None)(scope, receive, send)
    assert not body and sent[0]["status"] == 403


@pytest.mark.parametrize("codec", ["auto", "h264"])
async def test_webrtc(c, codec):
    rtc = pytest.importorskip("aiortc", reason="needs the live extra")
    s = await call(c, "open_source", source=PATTERN)
    w = await call(c, "start_webrtc_server", session_id=s["session_id"], codec=codec)
    url = w["result"]["url"]
    page, _ = await asyncio.to_thread(get, url)
    assert b"<video" in page
    viewers = []
    for _ in range(2):
        viewer = rtc.RTCPeerConnection(rtc.RTCConfiguration(iceServers=[]))
        viewers.append(viewer)
        viewer.addTransceiver("video", direction="recvonly")
        await viewer.setLocalDescription(await viewer.createOffer())
        offer = {"sdp": viewer.localDescription.sdp, "type": "offer"}
        assert (await asyncio.to_thread(post, f"{url}offer", offer, origin="http://evil.example"))[
            0
        ] == 403
        status, answer = await asyncio.to_thread(post, f"{url}offer", offer)
        assert status == 200
        answer = json.loads(answer)
        await viewer.setRemoteDescription(rtc.RTCSessionDescription(answer["sdp"], answer["type"]))
    for viewer in viewers:
        async with asyncio.timeout(15):
            frames = [await viewer.getReceivers()[0].track.recv() for _ in range(10)]
        assert (frames[-1].width, frames[-1].height) == (320, 240)
        await viewer.close()
    assert (await close(c, w))["status"] == "completed"
    await close(c, s)


async def test_webrtc_refuses_private_ice_servers_and_unknown_secrets(c, env):
    pytest.importorskip("aiortc", reason="needs the live extra")
    s = (await call(c, "open_source", source=PATTERN))["session_id"]
    turn = {"url": "turn:127.0.0.1", "username": "me", "credential_ref": "NOPE"}
    assert "FMM_SECRET_NOPE" in await fails(
        c, "start_webrtc_server", session_id=s, ice_servers=[turn]
    )
    env.setenv("FMM_ALLOW_PRIVATE_URLS", "0")
    config.settings.cache_clear()
    assert "FMM_ALLOW_PRIVATE_URLS" in await fails(
        c, "start_webrtc_server", session_id=s, ice_servers=[turn]
    )


class FakePiGear(PiGear):
    """Without libcamera: what the server needs from the real one."""

    metadata = {"ExposureTime": 10000, "ColourGains": (1.5, 2.0), "CnnOutputTensor": [0.0] * 5000}  # noqa: RUF012

    def __init__(self, camera_num, resolution, framerate, logging, controls):
        assert (camera_num, controls) == (0, {"AnalogueGain": 2.0})
        self.resolution = resolution

    def start(self):
        return self

    def read(self):
        return np.zeros((*self.resolution[::-1], 3), np.uint8)

    def stop(self):
        pass


async def test_pi_camera(c, env):
    source = {"pi_camera": 0, "controls": {"AnalogueGain": 2.0}}
    assert "FMM_ALLOW_DEVICES" in await fails(c, "open_source", source=source)
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    assert "Cannot open Pi camera 0" in await fails(
        c, "open_source", source=source
    )  # no picamera2 here
    env.setattr(live, "PiGear", FakePiGear)
    s = await call(c, "open_source", source=source, resolution="320x240")
    r = await call(c, "read_frames", session_id=s["session_id"])
    assert r["width"] == 320 and r["camera"] == {"ExposureTime": 10000, "ColourGains": [1.5, 2.0]}
    await close(c, s)


@pytest.mark.skipif(sys.platform != "linux", reason="v4l2loopback is Linux only")
async def test_virtual_camera_without_the_module(env):
    env.setenv("FMM_TOOLSETS", "live")
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as client:
        s = await call(client, "open_source", source=PATTERN)
        assert "modprobe v4l2loopback video_nr=250" in await fails(
            client, "start_virtual_camera", session_id=s["session_id"], device=250
        )


async def test_idle_and_lifetime_limits(c, env):
    env.setenv("FMM_SESSION_TTL", "2")
    config.settings.cache_clear()
    s = await call(c, "open_source", source=PATTERN)
    job = jobs.get(s["session_id"])
    rec = await call(
        c, "start_recording", output="busy.mp4", session_id=s["session_id"], max_duration=5
    )
    await until(lambda: jobs.get(rec["session_id"]).done)  # a recording keeps its source in use
    assert not job.done
    await until(lambda: job.done, 10)
    assert job.status == "completed" and "nothing used it" in job.error
    env.setenv("FMM_MAX_LIVE_SECONDS", "2")
    env.setenv("FMM_SESSION_TTL", "600")
    config.settings.cache_clear()
    s = await call(c, "open_source", source=PATTERN)
    job = jobs.get(s["session_id"])
    await until(lambda: job.done, 10)
    assert "deadline" in job.error


async def test_session_resources_and_updates(c):
    s = await call(c, "open_source", source=PATTERN)
    uri = f"fmm://sessions/{s['session_id']}"
    assert s["session_id"] in (await c.read_resource("fmm://sessions")).contents[0].text
    assert json.loads((await c.read_resource(uri)).contents[0].text)["result"]["width"] == 320
    frame = (await c.read_resource(f"{uri}/frame.jpg")).contents[0]
    assert frame.mime_type == "image/jpeg" and frame.blob
    async with asyncio.timeout(15), c.listen(resource_subscriptions=[uri]) as events:
        async for event in events:
            assert event.uri == uri
            break
    await close(c, s)
    with pytest.raises(MCPError):
        await c.read_resource(uri)


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
@pytest.mark.parametrize("how", ["hang up", "SIGTERM"])
async def test_server_end_finishes_live_sessions(env, how):
    """Over real stdio: the recording in progress is finished, and no
    FFmpeg survives.
    """
    env.setenv("FMM_TOOLSETS", "live")
    config.settings.cache_clear()
    out = config.settings().output_dir
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "fast_mcp_gears"], env=dict(os.environ)
    )
    killed = False
    try:
        async with Client(params) as c:
            s = await call(c, "open_source", source=PATTERN)
            await call(c, "start_recording", output="end.mp4", session_id=s["session_id"])
            await asyncio.sleep(1)
            if how == "SIGTERM":
                ps = subprocess.run(
                    ["ps", "-wweo", "pid=,ppid=,args="], capture_output=True, text=True
                ).stdout
                (pid,) = [
                    int(x.split()[0])
                    for x in ps.splitlines()
                    if int(x.split()[1]) == os.getpid() and "-m fast_mcp_gears" in x
                ]
                os.kill(pid, signal.SIGTERM)
                killed = True
                await until((out / "end.mp4").exists)
    except Exception:
        if not killed:  # afterwards the client may complain that its server is gone
            raise
    await until(lambda: not ffmpegs(out) and (out / "end.mp4").exists())
    assert duration(out / "end.mp4") > 0.5 and len(list(out.iterdir())) == 1


def test_microphone_names():
    ok = ("default", "hw:0", "plughw:1,0", "Microphone (USB Audio)", "Rob's Mic, Intel® (2)")
    bad = ("tee:0,'|id',raw", "file:x", "a:b", "x\ny", "")
    check = TypeAdapter(live.Microphone)
    for name in ok:
        assert check.validate_python(name) == name
    for name in bad:
        with pytest.raises(ValidationError):
            check.validate_python(name)


async def test_record_with_a_microphone(c, env, monkeypatch):
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    monkeypatch.setattr(live, "_microphone", lambda _: ("lavfi", "sine,arealtime"))
    s = await call(c, "open_source", source=PATTERN)
    rec = await call(
        c,
        "start_recording",
        output="mic.mp4",
        session_id=s["session_id"],
        microphone="default",
        max_duration=1,
    )
    await until(lambda: jobs.get(rec["session_id"]).done)
    done = await call(c, "get_session", session_id=rec["session_id"])
    assert done["status"] == "completed", done["error"]
    path = done["result"]["path"]
    assert "Audio: aac" in probe(path) and 0.8 < duration(path) < 1.3
    await close(c, s)


async def test_key_cannot_reach_the_host_name(c):
    with pytest.raises(ToolError, match="host name"):
        live._destination("rtmp://{key}.example/app", "TEST")


@pytest.mark.skipif(not _display_available(), reason="no display")
async def test_record_screen(env):
    env.setenv("FMM_TOOLSETS", "live")
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        r = await call(
            c,
            "record_screen",
            output="s.mp4",
            max_duration=1,
            fps=10,
            region={"left": 0, "top": 0, "width": 64, "height": 48},
        )
        await until(lambda: jobs.get(r["session_id"]).done)
        path = (await call(c, "get_session", session_id=r["session_id"]))["result"]["path"]
        assert "64x48" in probe(path) and 0.8 < duration(path) < 1.2


@pytest.mark.skipif(sys.platform != "win32" or not _display_available(), reason="Windows only")
async def test_one_capture_per_monitor_on_windows(env):
    env.setenv("FMM_TOOLSETS", "live,frames")
    env.setenv("FMM_ALLOW_DEVICES", "1")
    config.settings.cache_clear()
    region = {"left": 0, "top": 0, "width": 64, "height": 48}
    async with Client(server.build()) as c:
        s = await call(c, "open_source", source={"screen": 1, "region": region})
        for tool, args in (
            ("record_screen", {"output": "s.mp4"}),
            ("capture_screenshot", {}),
            ("open_source", {"source": {"screen": 1}}),
        ):
            assert "already being captured" in await fails(c, tool, **args)
        assert not jobs.get(s["session_id"]).done
        await call(c, "close_session", session_id=s["session_id"])
        # two screenshots at once wait for each other
        both = [c.call_tool("capture_screenshot", {"region": region}) for _ in range(2)]
        for r in await asyncio.gather(*both):
            assert r.structured_content == {"width": 64, "height": 48}
