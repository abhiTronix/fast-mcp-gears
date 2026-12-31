"""Jobs: handles, progress, cancel, limits, expiry, and no FFmpeg left
behind.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from fast_mcp_gears import config, jobs, server
from fast_mcp_gears.tools import edit

pytestmark = pytest.mark.anyio

LONG = {
    "output": "long.mp4",
    "duration": 600,
    "width": 1920,
    "height": 1080,
}  # minutes of encoding


class Data(BaseModel):
    n: int = 1


def ffmpegs(out_dir: Path) -> list[str]:
    """FFmpeg processes writing under `out_dir`."""
    if os.name == "nt":
        pytest.skip("needs ps")
    lines = subprocess.run(
        ["ps", "-wweo", "args"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    return [line for line in lines if str(out_dir) in line and "ffmpeg" in line]


async def until(condition, timeout: float = 10) -> None:
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "timed out"
        await asyncio.sleep(0.05)


def limits(env, **values: int) -> Path:
    for name, value in values.items():
        env.setenv(f"FMM_{name}", str(value))
    config.settings.cache_clear()
    return config.settings().output_dir


async def test_slow_call_becomes_session_and_close_stops_it(env):
    out = limits(env, MAX_SYNC_SECONDS=1)
    async with Client(server.build()) as c:
        r = await c.call_tool("generate_test_video", LONG)
        s = r.structured_content
        assert (
            not r.is_error and s["status"] == "running" and s["session_id"] and s["result"] is None
        )
        assert (
            s["kind"] == "generate_test_video"
            and s["total_sec"] == 600
            and s["expires_in_sec"] is None
        )
        assert ffmpegs(out)
        assert not (out / "long.mp4").exists()  # nothing under the final name until it is complete
        listed = (await c.call_tool("list_sessions", {})).structured_content["sessions"]
        assert [x["session_id"] for x in listed] == [s["session_id"]]
        await until(lambda: jobs.get(s["session_id"]).snapshot().progress)
        r = await c.call_tool("close_session", {"session_id": s["session_id"]})
        assert r.structured_content["status"] == "cancelled"
        assert not ffmpegs(out) and not list(out.iterdir())
        r = await c.call_tool("get_session", {"session_id": s["session_id"]})
        assert r.is_error and "Unknown or expired" in r.content[0].text


async def test_background_job_result_is_read_later(client, clip):
    clip("basic.mp4")
    r = await client.call_tool(
        "transcode_video", {"source": "basic.mp4", "output": "bg.mp4", "background": True}
    )
    sid = r.structured_content["session_id"]
    assert sid and r.structured_content["status"] in ("queued", "running")
    await until(lambda: jobs.get(sid).done)
    r = await client.call_tool("get_session", {"session_id": sid})
    s = r.structured_content
    assert s["status"] == "completed" and s["progress"] == 1 and s["expires_in_sec"] > 0
    assert Path(s["result"]["path"]).is_file() and r.content[0].type == "resource_link"
    await client.call_tool("close_session", {"session_id": sid})
    assert Path(s["result"]["path"]).is_file()  # closing a finished job keeps its files


async def test_failed_background_job_reports_its_error(client, clip):
    clip("vfr.mkv")
    r = await client.call_tool(
        "add_watermark",
        {"source": "vfr.mkv", "image": "vfr.mkv", "output": "bad.mp4", "background": True},
    )
    sid = r.structured_content["session_id"]
    await until(lambda: jobs.get(sid).done)
    s = (await client.call_tool("get_session", {"session_id": sid})).structured_content
    assert s["status"] == "failed" and "FFmpeg failed" in s["error"] and s["result"] is None


async def test_progress_is_reported_and_call_cancel_stops_ffmpeg(env):
    out = limits(env)
    seen: list[tuple[float, float | None]] = []

    async def progress(done: float, total: float | None, message: str | None) -> None:
        seen.append((done, total))

    async with Client(server.build()) as c:
        call = asyncio.create_task(
            c.call_tool("generate_test_video", LONG, progress_callback=progress)
        )
        await until(lambda: len(seen) >= 2)
        assert seen[0][0] < seen[1][0] and seen[0][1] == 600 and ffmpegs(out)
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        await until(lambda: not ffmpegs(out) and not list(out.iterdir()))


async def test_server_shutdown_stops_jobs(env, clip):
    """Over real stdio: the client hangs up while a job runs; no FFmpeg
    and no file survive.
    """
    out = limits(env)
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "fast_mcp_gears"], env=dict(os.environ)
    )
    async with Client(params) as c:
        r = await c.call_tool(
            "transcode_video",
            {
                "source": clip("long120.mp4").name,
                "output": "t.mp4",
                "background": True,
                "filters": [{"op": "scale", "w": 3840, "h": 2160}],
            },
        )
        assert not r.is_error, r.content[0].text
        await until(lambda: any("t.mp4" in p for p in ffmpegs(out)))
    await until(lambda: not ffmpegs(out))
    assert not [p for p in out.iterdir() if "t.mp4" in p.name]


@pytest.mark.parametrize(
    "tool",
    [
        "stabilize_video",
        "package_adaptive_stream",
        "analyze_video",
        "vidstab detect",
        "vidstab transform",
        "remove_silence",
    ],
)
async def test_close_stops_frame_and_streamgear_jobs(client, clip, tool):
    out = config.settings().output_dir
    args = {"source": clip("long120.mp4").name, "background": True}
    after = 0  # seconds of progress before closing; a second pass reports from 120 on
    if tool.startswith("vidstab"):
        if "vidstabtransform" not in edit._capability(config.settings().ffmpeg, "filters"):
            pytest.skip("FFmpeg without libvidstab")
        args |= {"output": "s.mp4", "mode": "vidstab"}
        after = 120 if tool.endswith("transform") else 0
        tool = "stabilize_video"
    elif tool == "stabilize_video":
        args["output"] = "s.mp4"
    elif tool == "remove_silence":
        args |= {"source": clip("pauses.mp4").name, "output": "s.mp4"}
        after = 120
    elif tool == "package_adaptive_stream":
        args |= {
            "output_dir": "pkg",
            "ladder": [{"resolution": "3840x2880", "video_bitrate": "9M"}],
        }
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    sid = r.structured_content["session_id"]
    await until(lambda: jobs.get(sid).snapshot().processed_sec > after, timeout=60)
    r = await client.call_tool("close_session", {"session_id": sid})
    assert r.structured_content["status"] == "cancelled", r.structured_content
    assert not ffmpegs(config.settings().roots[0]) and not ffmpegs(out) and not list(out.iterdir())


async def test_limits_queue_and_expiry(env):
    limits(env, MAX_JOBS=1, MAX_SESSIONS=2, SESSION_TTL=1)
    started: list[int] = []

    def wait(job: jobs.Job):
        started.append(1)
        job.cancel.wait(10)
        job.check()
        return Data(), []

    first, second = jobs.start("a", wait), jobs.start("b", wait)
    try:
        await until(lambda: started)
        assert (
            first.status == "running" and second.status == "queued" and len(started) == 1
        )  # FMM_MAX_JOBS
        with pytest.raises(ToolError, match="FMM_MAX_SESSIONS"):
            jobs.start("c", wait)
        second.stop()  # never ran
        assert second.status == "cancelled" and second.done
        await asyncio.sleep(1.2)  # past the TTL: the finished one goes, the running one stays
        assert jobs.all_jobs() == [first] and first.status == "running"
        with pytest.raises(ToolError, match="Unknown or expired"):
            jobs.get(second.id)
    finally:
        jobs.shutdown()
    assert first.status == "cancelled" and not jobs.all_jobs()


async def test_second_shutdown_waits_too(env):
    """SIGTERM arrives while the server is already shutting down: the
    cleanup must still finish.
    """
    limits(env)

    def slow_cleanup(job: jobs.Job):
        job.cancel.wait(10)
        time.sleep(0.5)
        job.check()

    job = jobs.start("a", slow_cleanup)
    await until(lambda: job.status == "running")
    first = asyncio.create_task(asyncio.to_thread(jobs.shutdown))
    await until(job.cancel.is_set)
    assert not job.done
    jobs.shutdown()
    assert job.done and not jobs.all_jobs()
    await first


async def test_system_exit_in_work_fails_the_job(env):
    def bail(job: jobs.Job):
        sys.exit("a library gave up")

    job = jobs.start("a", bail)
    await until(lambda: job.done)
    assert job.status == "failed" and "SystemExit: a library gave up" in job.error
    jobs.forget(job)


async def test_deadline_fails_the_job(env, monkeypatch):
    limits(env)
    monkeypatch.setattr(jobs, "DEADLINE", 0.2)

    def wait(job: jobs.Job):
        job.cancel.wait(10)
        job.check()

    job = jobs.start("a", wait)
    await until(lambda: job.done)
    assert job.status == "failed" and "deadline" in job.error
    jobs.forget(job)
