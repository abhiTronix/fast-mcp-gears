"""Sending pictures over NetGear: every pattern over loopback, security, refusals."""

from __future__ import annotations

import asyncio
import importlib.util
import stat

import pytest
from mcp import Client

from fast_mcp_gears import config, jobs, server
from fast_mcp_gears.tools import network

from .test_jobs import until
from .test_live import PATTERN, call, close, duration, fails, free_port

pytestmark = pytest.mark.anyio
HERE = {"address": "127.0.0.1"}
needs_msgspec = pytest.mark.skipif(not importlib.util.find_spec("msgspec"), reason="needs the live extra")


@pytest.fixture
async def c(env, tmp_path):
    env.setenv("HOME", str(tmp_path))  # keys and sockets
    env.setenv("FMM_TOOLSETS", "live,network")
    env.setenv("FMM_ALLOW_PRIVATE_URLS", "1")
    config.settings.cache_clear()
    async with Client(server.build()) as client:
        yield client
    assert not jobs.all_jobs()


async def pictures(c: Client, session: dict, count: int = 10) -> dict:
    """Wait for that many, and return what the session says then."""
    feed = jobs.get(session["session_id"])
    await until(lambda: feed.done or (feed.feed and feed.feed.count >= count), 20)
    return (await call(c, "get_session", session_id=session["session_id"]))["result"]["picture"]


async def ended(session: dict) -> jobs.Job:
    job = jobs.get(session["session_id"])
    await until(lambda: job.done, 20)
    return job


@pytest.mark.parametrize("pattern", network.PATTERNS)
@pytest.mark.parametrize("protocol", ["tcp", "ipc"])
async def test_send_and_receive(c, protocol, pattern):
    s = await call(c, "open_source", source=PATTERN)
    same = {"ports": [free_port()], "protocol": protocol, "pattern": pattern}
    r = await call(c, "start_netgear_receiver", **same)
    assert r["status"] == "running" and r["result"]["picture"] is None
    a = await call(c, "start_netgear_sender", session_id=s["session_id"], **same, **HERE if protocol == "tcp" else {})
    picture = await pictures(c, r)
    assert (picture["width"], picture["height"]) == (320, 240)
    await close(c, a)
    assert (await ended(r)).status == "completed"  # the sender said goodbye


@pytest.mark.parametrize("kind", ["sync", pytest.param("async", marks=needs_msgspec)])
async def test_big_frames_do_not_push_out_the_goodbye(c, kind):
    s = await call(c, "open_source", source=PATTERN | {"width": 1920, "height": 1080})
    port = free_port()
    if kind == "sync":
        r = await call(c, "start_netgear_receiver", ports=[port], pattern="pub_sub")
        a = await call(c, "start_netgear_sender", session_id=s["session_id"], ports=[port], pattern="pub_sub",
                       jpeg_quality=None, **HERE)
    else:
        r = await call(c, "start_netgear_async", role="receive", port=port, pattern="pub_sub")
        a = await call(c, "start_netgear_async", role="send", session_id=s["session_id"], port=port,
                       pattern="pub_sub", **HERE)
    await pictures(c, r)
    await close(c, a)
    assert (await ended(r)).status == "completed"


async def test_received_pictures_are_recorded(c, tmp_path):
    s = await call(c, "open_source", source=PATTERN)
    port = free_port()
    r = await call(c, "start_netgear_receiver", ports=[port])
    assert "no frames" in await fails(c, "start_recording", session_id=r["session_id"], output="r.mp4")
    await call(c, "start_netgear_sender", session_id=s["session_id"], ports=[port], **HERE)
    await pictures(c, r)
    rec = await call(c, "start_recording", session_id=r["session_id"], output="r.mp4", max_duration=2)
    assert (await ended(rec)).status == "completed"
    assert 1.7 < duration(tmp_path / "out/r.mp4") < 2.3
    for x in (r, s):
        await close(c, x)


async def test_several_senders_make_a_grid(c):
    small = await call(c, "open_source", source=PATTERN)
    big = await call(c, "open_source", source=PATTERN | {"width": 640, "height": 480})
    ports = [free_port(), free_port()]
    r = await call(c, "start_netgear_receiver", ports=ports, pattern="pub_sub")
    for s, port in zip((small, big), ports, strict=True):
        await call(c, "start_netgear_sender", session_id=s["session_id"], ports=[port], pattern="pub_sub",
                   multi_server=True, **HERE)
    picture = await pictures(c, r, 60)
    assert picture["width"] == 2 * picture["height"] * 4 // 3
    sheet = jobs.get(r["session_id"]).feed.grab()
    half = sheet.shape[1] // 2
    assert sheet[:, :half].any() and sheet[:, half:].any()


async def test_one_sender_for_several_receivers(c):
    s = await call(c, "open_source", source=PATTERN)
    ports = [free_port(), free_port()]
    both = [await call(c, "start_netgear_receiver", ports=[p], pattern="pub_sub", multi_client=True) for p in ports]
    await call(c, "start_netgear_sender", session_id=s["session_id"], ports=ports, pattern="pub_sub", **HERE)
    for r in both:
        assert (await pictures(c, r))["width"] == 320


async def test_secure_mode(c, tmp_path):
    s = await call(c, "open_source", source=PATTERN)
    port = free_port()
    secure = {"ports": [port], "secure": "ironhouse"}
    assert "generate_netgear_keys" in await fails(c, "start_netgear_receiver", **secure)
    keys = await call(c, "generate_netgear_keys")
    again = await call(c, "generate_netgear_keys")
    assert keys["created"] and not again["created"] and keys["fingerprints"] == again["fingerprints"]
    assert stat.S_IMODE((tmp_path / ".fast-mcp-gears").stat().st_mode) == 0o700
    r = await call(c, "start_netgear_receiver", **secure, allowed_ips=["127.0.0.1"])
    a = await call(c, "start_netgear_sender", session_id=s["session_id"], **secure, **HERE)
    await pictures(c, r)
    await close(c, a)
    assert (await call(c, "generate_netgear_keys", overwrite=True))["fingerprints"] != keys["fingerprints"]


async def test_stranger_without_keys_gets_nothing(c):
    s = await call(c, "open_source", source=PATTERN)
    await call(c, "generate_netgear_keys")
    port = free_port()
    r = await call(c, "start_netgear_receiver", ports=[port], secure="stonehouse")
    assert "answer" in await fails(c, "start_netgear_sender", session_id=s["session_id"], ports=[port], **HERE)
    assert jobs.get(r["session_id"]).feed is None
    await close(c, r)


@needs_msgspec
@pytest.mark.parametrize("pattern", ["pair", "req_rep", "pub_sub"])
async def test_async_kind(c, pattern):
    s = await call(c, "open_source", source=PATTERN)
    same = {"port": free_port(), "pattern": pattern}
    r = await call(c, "start_netgear_async", role="receive", **same)
    a = await call(c, "start_netgear_async", role="send", session_id=s["session_id"], **same, **HERE)
    assert (await pictures(c, r))["height"] == 240
    await close(c, a)
    assert (await ended(r)).status == "completed"


@needs_msgspec
async def test_waiting_receivers_close_at_once(c):
    for tool, args in (("start_netgear_receiver", {"ports": [free_port()]}),
                       ("start_netgear_async", {"role": "receive", "port": free_port()})):
        r = await call(c, tool, **args)
        async with asyncio.timeout(3):
            assert (await close(c, r))["status"] == "completed"


async def test_refusals(c, env):
    s = (await call(c, "open_source", source=PATTERN))["session_id"]
    port = free_port()
    send = {"session_id": s, "ports": [port]}
    for args, says in (
        (send, "address"),
        (send | HERE | {"protocol": "ipc"}, "address"),
        (send | HERE | {"ports": [port, port + 1]}, "another pattern"),
        (send | HERE | {"ports": [port, port], "pattern": "pub_sub"}, "once"),
        (send | HERE | {"secure": "ironhouse"}, "no keys"),
        (send | HERE | {"ssh_tunnel": "me@127.0.0.1", "protocol": "ipc"}, "tcp"),
        (send | HERE | {"ssh_tunnel": "-oProxyCommand=x"}, "pattern"),
        (send | {"address": "-x"}, "pattern"),
    ):
        assert says in await fails(c, "start_netgear_sender", **args), args
    assert "secure" in await fails(c, "start_netgear_receiver", ports=[port], allowed_ips=["127.0.0.1"])
    r = await call(c, "start_netgear_receiver", ports=[port])
    assert "Cannot listen" in await fails(c, "start_netgear_receiver", ports=[port])
    await close(c, r)
    env.setenv("FMM_ALLOW_PRIVATE_URLS", "0")
    config.settings.cache_clear()
    assert "FMM_ALLOW_PRIVATE_URLS" in await fails(c, "start_netgear_sender", **send, **HERE)


@needs_msgspec
async def test_async_refuses_push_pull_sender(c):
    s = await call(c, "open_source", source=PATTERN)
    assert "push_pull" in await fails(c, "start_netgear_async", role="send", port=1234, pattern="push_pull",
                                      session_id=s["session_id"], **HERE)
