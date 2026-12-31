"""Protocol round-trips through the in-memory client, plus one real
stdio session.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import sys
import tomllib
from pathlib import Path

import pytest
from mcp import Client, MCPError
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError
from packaging.version import Version

from fast_mcp_gears import config, server

pytestmark = pytest.mark.anyio
VERBS = {
    "probe",
    "grab",
    "extract",
    "trim",
    "stabilize",
    "remove",
    "compose",
    "transcode",
    "package",
    "get",
}


GROUP_TOOLS = {
    "inspect": {"system_info", "list_ffmpeg_capabilities", "probe_media", "list_capture_devices"},
    "frames": {
        "grab_frame",
        "extract_frames",
        "extract_keyframes",
        "frame_timeline",
        "analyze_video",
        "storyboard",
    },
    "edit": {
        "trim_video",
        "video_to_gif",
        "generate_test_video",
        "extract_audio",
        "replace_audio",
        "images_to_video",
        "transcode_video",
        "stabilize_video",
        "remove_silence",
        "compose_videos",
        "add_watermark",
        "package_adaptive_stream",
    },
}
SESSION_TOOLS = {"get_session", "list_sessions", "close_session"}  # registered with every group


async def test_default_tools_listed_with_annotations_and_schema(client):
    tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == SESSION_TOOLS.union(*GROUP_TOOLS.values())
    for name, t in tools.items():
        assert t.output_schema and t.description, name
        writes = name in GROUP_TOOLS["edit"]
        assert bool(t.annotations.destructive_hint) is writes, name
        assert t.annotations.read_only_hint is not (writes or name == "close_session"), name


async def test_system_info(client, media_root):
    r = await client.call_tool("system_info", {})
    assert not r.is_error
    info = r.structured_content
    v = info["versions"]
    assert Version(v["vidgear"]) >= Version("0.4.1") and Version(v["deffcode"]) >= Version("0.3.3")
    assert os.path.isabs(info["ffmpeg"]["path"]) and info["ffmpeg"]["configuration"]
    assert info["roots"] == [str(media_root)]
    assert info["toolsets"] == ["edit", "frames", "inspect"]


@pytest.mark.parametrize(
    "kind", ["encoders", "decoders", "demuxers", "pixfmts", "protocols", "hwaccels", "filters"]
)
async def test_list_ffmpeg_capabilities(client, kind):
    r = await client.call_tool("list_ffmpeg_capabilities", {"kind": kind})
    assert not r.is_error
    sc = r.structured_content
    assert sc["count"] == len(sc["items"])
    if kind != "hwaccels":  # a build may have none
        assert sc["count"] > 0


async def test_capability_filter_and_bpp(client):
    r = await client.call_tool(
        "list_ffmpeg_capabilities", {"kind": "pixfmts", "filter": "YUV420P"}
    )
    sc = r.structured_content
    assert "yuv420p" in sc["items"] and sc["bits_per_pixel"]["yuv420p"] == 12
    assert all("yuv420p" in i for i in sc["items"])
    sc = (
        await client.call_tool("list_ffmpeg_capabilities", {"kind": "encoders", "filter": "264"})
    ).structured_content
    assert "libx264" in sc["items"]


async def test_bad_argument_is_error(client):
    r = await client.call_tool("list_ffmpeg_capabilities", {"kind": "bogus"})
    assert r.is_error


async def test_toolsets_gate_registration(env):
    env.setenv("FMM_TOOLSETS", "frames")
    config.settings.cache_clear()
    async with Client(server.build()) as c:
        assert {t.name for t in (await c.list_tools()).tools} == GROUP_TOOLS[
            "frames"
        ] | SESSION_TOOLS
        assert {
            p.name for p in (await c.list_prompts()).prompts
        } == set()  # each needs inspect too


async def test_errors_are_redacted(env, caplog):
    caplog.set_level(logging.INFO)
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
        assert "leaky" in caplog.text and key not in caplog.text  # the SDK logs the error too
        r = await c.call_tool("echo", {})
        assert key not in str(r.content) and key not in str(r.structured_content)
    broken = logging.LogRecord("x", logging.INFO, "", 0, "one %s two %s", ("x",), None)
    assert server._REDACT_LOGS.filter(broken)  # a malformed log call is left for logging to report


async def test_resources(client, env):
    system = await client.read_resource("fmm://system")
    assert json.loads(system.contents[0].text)["versions"]["vidgear"]
    out = config.settings().output_dir
    (out / "sub").mkdir()
    (out / "sub" / "a b.bin").write_bytes(b"\x00\x01")
    r = await client.read_resource("fmm://outputs/sub/a%20b.bin")
    assert base64.b64decode(r.contents[0].blob) == b"\x00\x01"
    for uri in (
        "fmm://outputs/../secret",
        "fmm://outputs/%2E%2E/secret",
        "fmm://outputs/missing.bin",
        "fmm://outputs/sub",
    ):
        with pytest.raises(MCPError):
            await client.read_resource(uri)


async def test_prompts(client):
    prompts = {p.name for p in (await client.list_prompts()).prompts}
    assert prompts == {"watch_video", "fix_shaky_footage", "make_streamable"}
    tools = {t.name for t in (await client.list_tools()).tools}
    for name in prompts:
        text = (await client.get_prompt(name, {"source": "a b.mp4"})).messages[0].content.text
        assert "'a b.mp4'" in text
        # every tool a prompt names exists
        named = {
            w for w in re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", text) if w.split("_")[0] in VERBS
        }
        assert named and named <= tools, name


async def test_skills(client):
    tools = {t.name for t in (await client.list_tools()).tools}
    skills = list((Path(__file__).parents[1] / "skills").glob("*/SKILL.md"))
    assert skills
    for skill in skills:
        text = skill.read_text("utf-8")
        assert re.search(r"^name: (.+)$", text, re.M)[1] == skill.parent.name
        named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", text))
        assert named and named <= tools, skill


def test_versions_agree():
    root = Path(__file__).parents[1]
    version = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    plugin = json.loads((root / ".claude-plugin/plugin.json").read_text("utf-8"))
    changelog = (root / "CHANGELOG.md").read_text("utf-8")
    assert plugin["version"] == version
    for client in (".codex-plugin", ".cursor-plugin", ".plugin"):
        other = json.loads((root / client / "plugin.json").read_text("utf-8"))
        server = other["mcpServers"]["gears"]
        assert other["version"] == version and server["args"] == [f"fast-mcp-gears=={version}"]
        assert server["env"] == {"FMM_REQUIRE_ROOTS": "1"}  # never fall back to the cwd
    registry = json.loads((root / "server.json").read_text("utf-8"))
    pypi, image = registry["packages"]
    assert registry["version"] == pypi["version"] == version
    assert image["identifier"].endswith(f":{version}")
    assert re.search(r"^## \[(\d.*?)\]", changelog, re.M)[1] == version


async def test_stdio_round_trip(env):
    """The real entry point over stdio: no stray bytes on stdout break
    the JSON-RPC stream.
    """
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "fast_mcp_gears"], env=dict(os.environ)
    )
    async with Client(params) as c:
        tools = {t.name for t in (await c.list_tools()).tools}
        assert "system_info" in tools
        r = await c.call_tool("system_info", {})
        assert not r.is_error and r.structured_content["versions"]["vidgear"]
