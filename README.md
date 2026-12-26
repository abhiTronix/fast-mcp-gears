<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/banner.webp" alt="Fast MCP Gears: video tools for AI agents">

# Fast MCP Gears

<!-- mcp-name: io.github.abhiTronix/fast-mcp-gears -->

[![CI](https://github.com/abhiTronix/fast-mcp-gears/actions/workflows/ci.yml/badge.svg)](https://github.com/abhiTronix/fast-mcp-gears/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://github.com/abhiTronix/fast-mcp-gears/blob/main/pyproject.toml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE)

**Video tools for AI agents.** Watch, edit, package and stream video from any Model Context Protocol (MCP) client. Fast, local, no cloud.

> **Early development.** Tools and their parameters may still change.

An MCP server gives an AI agent, such as Claude Code, Codex or Cursor, tools it can call. This one lets the agent look at a video, cut and convert it, remove camera shake, package it for streaming, and record or broadcast a camera, a screen or a stream. Everything runs on your machine with FFmpeg, on the folders you allow.

<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/session.gif" alt="A terminal recording of Claude Code. Asked to look at shaky.mp4 and stabilize it, the agent calls system_info, probe_media, storyboard, stabilize_video and extract_frames, then says what the video shows, that the shake is gone and that the edges are slightly cropped">

*A real Claude Code session with this server on a generated test clip. Only the waits are shortened.*

<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/storyboard.webp" alt="A contact sheet of twelve frames in a 4 by 3 grid, two from each of six scenes, each labelled with its scene number and time: a test pattern, a Mandelbrot fractal, a Sierpinski carpet, SMPTE colour bars, a blue gradient and a cellular automaton">

*What the agent sees when it watches a video: one `storyboard` call on an 18-second test clip returns six scenes as one image, plus their start and end times. Real server output.*

## What you can ask it

- "What happens in `interview.mp4`?" The agent probes the file, looks at a storyboard, then at single frames where it needs a closer look.
- "Cut the first ten seconds and make it a GIF." Or convert it, swap the audio, add a logo, put two videos side by side.
- "This clip is shaky, fix it." The agent compares the stabilizers on a short sample and runs the best one on the whole video.
- "Make it streamable." DASH or HLS in several resolutions; with the `serve` group on, played in a browser on your machine.
- "Record my screen for a minute" or "broadcast the camera to my RTMP server." Off until you allow devices and live tools.
- "Send the camera's picture to the machine in the next room," with VidGear's NetGear. Also off by default.

Four short videos, made from real server output (click to play):

| | |
|---|---|
| [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-watch.webp" alt="Watch a video: a storyboard of six scenes in one image">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-watch.mp4) | [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-stabilize.webp" alt="Fix shaky footage: the original next to three stabilized versions">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-stabilize.mp4) |
| [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-stream.webp" alt="Make it streamable: an HLS stream playing in a browser">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-stream.mp4) | [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-live.webp" alt="Watch it live: a source on a web page over WebRTC">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-live.mp4) |

## Quick start

In Claude Code, the repository is a plugin; you do not clone anything. You need [uv](https://docs.astral.sh/uv/) and FFmpeg 5.1 or newer on `PATH`.

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

The plugin asks for the folders the server may read. Then ask, for example: *"Watch demo.mp4 and tell me what is in it."* To turn on more tool groups or allow devices, run `/plugin configure gears@fast-mcp-gears` ([plugin options](https://abhitronix.github.io/fast-mcp-gears/install/claude-code/#plugin-options)).

> **First start:** the first session installs the dependencies, which takes a few minutes, so `/mcp` may show the `gears` server as failed. When the plugin says its dependencies are installed, run `/mcp reconnect plugin:gears:gears`. Later sessions connect on their own.

Other ways to run it:

- **Codex, VS Code, Cursor, Copilot CLI, Claude Desktop, ChatGPT desktop:** add `uvx fast-mcp-gears` to the client as its command, or `pip install fast-mcp-gears` and run `python -m fast_mcp_gears`. [Clients](https://abhitronix.github.io/fast-mcp-gears/install/clients/)
- **Over HTTP:** start the server yourself, so several clients can share it and jobs go on without one. [HTTP](https://abhitronix.github.io/fast-mcp-gears/install/http/)
- **Docker:** Python, FFmpeg and the server in one image. [Docker](https://abhitronix.github.io/fast-mcp-gears/install/docker/)

Requirements and every option: [Get started](https://abhitronix.github.io/fast-mcp-gears/install/).

## Tools at a glance

Groups are turned on with `FMM_TOOLSETS` (the plugin's `toolsets` option); see [Configuration](https://abhitronix.github.io/fast-mcp-gears/configuration/). Each group's page lists every parameter.

<!-- generated by docs/gen_tools.py: edit the code, not this part -->

| Group | Default | Tools |
|---|---|---|
| [`inspect`](https://abhitronix.github.io/fast-mcp-gears/tools/inspect/) (4) | On | `system_info`, `list_ffmpeg_capabilities`, `probe_media`, `list_capture_devices` |
| [`frames`](https://abhitronix.github.io/fast-mcp-gears/tools/frames/) (8) | On | `grab_frame`, `extract_frames`, `extract_keyframes`, `frame_timeline`, `analyze_video`, `storyboard`, `capture_screenshot`, `capture_camera_snapshot` |
| [`edit`](https://abhitronix.github.io/fast-mcp-gears/tools/edit/) (11) | On | `trim_video`, `video_to_gif`, `generate_test_video`, `extract_audio`, `replace_audio`, `images_to_video`, `transcode_video`, `stabilize_video`, `compose_videos`, `add_watermark`, `package_adaptive_stream` |
| [`live`](https://abhitronix.github.io/fast-mcp-gears/tools/live/) (8) | Off | `open_source`, `read_frames`, `start_recording`, `monitor_stream`, `start_restream`, `start_live_adaptive_stream`, `record_screen`, `start_virtual_camera` |
| [`serve`](https://abhitronix.github.io/fast-mcp-gears/tools/serve/) (3) | Off | `serve_directory`, `start_preview_server`, `start_webrtc_server` |
| [`network`](https://abhitronix.github.io/fast-mcp-gears/tools/network/) (4) | Off | `start_netgear_sender`, `start_netgear_receiver`, `start_netgear_async`, `generate_netgear_keys` |
| [`expert`](https://abhitronix.github.io/fast-mcp-gears/tools/expert/) (2) | Off | `run_ffmpeg`, `decode_custom` |
| [`sessions`](https://abhitronix.github.io/fast-mcp-gears/tools/basics/) (3) | Always on | `get_session`, `list_sessions`, `close_session` |

<!-- end of generated part -->

The `expert` group also needs `FMM_ALLOW_RAW_FFMPEG=1`. [Prompts](https://abhitronix.github.io/fast-mcp-gears/prompts/) are short recipes that chain these tools for common jobs, such as watching a video or fixing shaky footage.

## Safety

- **Files:** the server reads only under `FMM_ROOTS` and writes only under `FMM_OUTPUT_DIR`, and never replaces a file unless asked.
- **Addresses:** URLs on private, loopback and cloud-metadata addresses are refused unless you allow them, and FFmpeg cannot be pointed at local files through a remote playlist.
- **Off by default:** cameras, screens and microphones (`FMM_ALLOW_DEVICES`); the `live`, `serve`, `network` and `expert` groups.
- **Secrets:** a tool call names a stream key, never contains it. Keys, HTTP tokens and URL passwords are replaced with `***` in every result, error and log line.

Read [Safety](https://abhitronix.github.io/fast-mcp-gears/safety/) for the limits, and [PRIVACY.md](https://github.com/abhiTronix/fast-mcp-gears/blob/main/PRIVACY.md) for what the server reads, keeps and sends. Report a vulnerability as [SECURITY.md](https://github.com/abhiTronix/fast-mcp-gears/blob/main/SECURITY.md) says, not in a public issue.

## Documentation

The full guide is at **[abhitronix.github.io/fast-mcp-gears](https://abhitronix.github.io/fast-mcp-gears/)**: [installation](https://abhitronix.github.io/fast-mcp-gears/install/), [tools](https://abhitronix.github.io/fast-mcp-gears/tools/) and [how they work](https://abhitronix.github.io/fast-mcp-gears/tools/basics/), [configuration](https://abhitronix.github.io/fast-mcp-gears/configuration/), [performance](https://abhitronix.github.io/fast-mcp-gears/performance/) and [troubleshooting](https://abhitronix.github.io/fast-mcp-gears/troubleshooting/).

## Contributing

Bug reports and pull requests are welcome. [Contributing](https://abhitronix.github.io/fast-mcp-gears/contributing/) covers the setup with uv, the tests, the code style and how the tool reference is generated. Everyone taking part follows the [code of conduct](https://github.com/abhiTronix/fast-mcp-gears/blob/main/CODE_OF_CONDUCT.md).

## License

[Apache-2.0](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE).

Built on [VidGear](https://github.com/abhiTronix/vidgear), [DeFFcode](https://github.com/abhiTronix/deffcode), [FFmpeg](https://ffmpeg.org), [OpenCV](https://opencv.org) and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
