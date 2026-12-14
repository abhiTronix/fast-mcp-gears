"""Protocol round-trips through the in-memory client, plus one real stdio session."""

from __future__ import annotations

import os
import sys

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError

from fast_mcp_gears import config, server

pytestmark = pytest.mark.anyio


async def test_inspect_tools_listed_with_annotations_and_schema(client):
    tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == {"system_info", "list_ffmpeg_capabilities"}
    for t in tools.values():
        assert t.annotations.read_only_hint and t.annotations.idempotent_hint
        assert t.output_schema and t.description


async def test_system_info(client, media_root):
    r = await client.call_tool("system_info", {})
    assert not r.is_error
    info = r.structured_content
    assert info["versions"]["vidgear"] >= "0.4.0" and info["versions"]["deffcode"] >= "0.3.1"
    assert os.path.isabs(info["ffmpeg"]["path"]) and info["ffmpeg"]["configuration"]
    assert info["roots"] == [str(media_root)]
    assert info["toolsets"] == ["edit", "frames", "inspect"]


@pytest.mark.parametrize("kind", ["encoders", "decoders", "demuxers", "pixfmts", "protocols", "hwaccels", "filters"])
async def test_list_ffmpeg_capabilities(client, kind):
    r = await client.call_tool("list_ffmpeg_capabilities", {"kind": kind})
    assert not r.is_error
    sc = r.structured_content
    assert sc["count"] == len(sc["items"])
    if kind != "hwaccels":  # a build may have none
        assert sc["count"] > 0


async def test_capability_filter_and_bpp(client):
    sc = (await client.call_tool("list_ffmpeg_capabilities", {"kind": "pixfmts", "filter": "YUV420P"})).structured_content
    assert "yuv420p" in sc["items"] and sc["bits_per_pixel"]["yuv420p"] == 12
    assert all("yuv420p" in i for i in sc["items"])
    sc = (await client.call_tool("list_ffmpeg_capabilities", {"kind": "encoders", "filter": "264"})).structured_content
    assert "libx264" in sc["items"]


async def test_bad_argument_is_error(client):
    r = await client.call_tool("list_ffmpeg_capabilities", {"kind": "bogus"})
    assert r.is_error


async def test_toolsets_gate_registration(env):
    env.setenv("FMM_TOOLSETS", "frames")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        assert (await c.list_tools()).tools == []


async def test_errors_are_redacted(env):
    key = "sk_live_TOPSECRET42"
    env.setenv("FMM_SECRET_YOUTUBE", key)
    config.settings.cache_clear()
    mcp = server.build()

    def leaky() -> str:
        """Fails with FFmpeg-like text that carries the stream key."""
        raise ToolError(f"Error opening output rtmp://u:p@a.rtmp.youtube.com/live2/{key}")

    def echo() -> str:
        """Returns the stream key in a normal result."""
        return f"pushing to /live2/{key}"

    mcp.add_tool(leaky)
    mcp.add_tool(echo)
    async with Client(mcp) as c:
        r = await c.call_tool("leaky", {})
        assert r.is_error
        text = r.content[0].text
        assert key not in text and "u:p@" not in text and "***" in text
        r = await c.call_tool("echo", {})
        assert key not in str(r.content) and key not in str(r.structured_content)


async def test_stdio_round_trip(env):
    """The real entry point over stdio: no stray bytes on stdout break the JSON-RPC stream."""
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "fast_mcp_gears.server"], env=dict(os.environ)
    )
    async with Client(params) as c:
        tools = {t.name for t in (await c.list_tools()).tools}
        assert "system_info" in tools
        r = await c.call_tool("system_info", {})
        assert not r.is_error and r.structured_content["versions"]["vidgear"]
