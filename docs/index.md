# fast-mcp-gears

An [MCP](https://modelcontextprotocol.io) server for video. MCP is the protocol that AI agents such as Claude Code, Codex or Cursor use to call tools; this server gives them tools to watch, edit, package and stream video, built on [VidGear](https://github.com/abhiTronix/vidgear), [DeFFcode](https://github.com/abhiTronix/deffcode) and FFmpeg.

!!! note "Early development"
    An agent can probe, watch, analyse, edit and package local files, and read public URLs (HLS included). With the `live` and `serve` groups on, it can also open cameras, screens and streams, record and broadcast them, and show them in a browser. The `network` group sends pictures between machines, and the server can also run [over HTTP](install/http.md) on your own machine or network.

## What you can ask it

- **Watch a video and summarise it.** A whole video fits in one picture of its scenes, the cheapest way for a model to see it.
- **Cut, convert and fix.** Trim, transcode (with GPU encoding where it works), make GIFs, swap audio, add a watermark, put videos side by side.
- **Remove camera shake**, with VidGear's stabilizers or FFmpeg's vid.stab, keeping the sound in sync.
- **Make a video streamable** as DASH or HLS in several resolutions, and serve it to a player.
- **Record or broadcast** a camera, a screen or a stream, to a file or to an RTMP, RTSP or SRT server.
- **Show a live picture in a browser**, over MJPEG or WebRTC, or **send it to another machine** with NetGear.

## Quick start

With [uv](https://docs.astral.sh/uv/) and FFmpeg installed, add the Claude Code plugin from a Claude Code session:

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

Then ask, for example: *"Look at holiday.mp4 and tell me what happens in it."*

The first start installs the dependencies and takes a few minutes: see [First start](install/claude-code.md#first-start). For other clients, Docker or HTTP, see [Install](install/index.md).

## Where to next

- [Tools](tools/index.md): every tool, its parameters and the groups that turn them on.
- [Configuration](configuration.md): the `FMM_*` environment variables.
- [Safety](safety.md): what the server allows and refuses, and why.
- [Troubleshooting](troubleshooting.md): Windows, WSL, FFmpeg builds and common errors.

fast-mcp-gears is licensed under [Apache-2.0](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE). It builds on VidGear, DeFFcode, FFmpeg and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
