<p align="center">
  <img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/banner.webp" alt="Fast MCP Gears: video tools for AI agents">
</p>

<h1 align="center">Fast MCP Gears</h1>

<!-- mcp-name: io.github.abhiTronix/fast-mcp-gears -->

<div align="center">

**Video tools for AI agents.** Watch, edit, package and stream video from any Model Context Protocol (MCP) client. Local, no account, no telemetry.

**[Quick start](#quick-start)&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;[What you can ask it](#what-you-can-ask-it)&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;[Tools](#tools-at-a-glance)&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;[Safety](#safety)&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;[Documentation](#documentation)**

[![PyPI](https://img.shields.io/pypi/v/fast-mcp-gears)](https://pypi.org/project/fast-mcp-gears/) [![Python versions](https://img.shields.io/pypi/pyversions/fast-mcp-gears)](https://pypi.org/project/fast-mcp-gears/) [![MCP Registry](https://img.shields.io/badge/MCP_Registry-listed-blue)](https://registry.modelcontextprotocol.io/?q=fast-mcp-gears) [![CI](https://github.com/abhiTronix/fast-mcp-gears/actions/workflows/ci.yml/badge.svg?branch=dev&event=pull_request)](https://github.com/abhiTronix/fast-mcp-gears/actions/workflows/ci.yml) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE)

<a href="https://www.producthunt.com/products/fast-mcp-gears?embed=true&amp;utm_source=badge-featured&amp;utm_medium=badge&amp;utm_campaign=badge-fast-mcp-gears" target="_blank" rel="noopener noreferrer"><img alt="Fast MCP Gears - Let your AI agent watch, edit and stream video | Product Hunt" width="250" height="54" src="https://api.producthunt.com/widgets/embed-image/v1/featured.svg?post_id=1394224&amp;theme=light&amp;t=1798745257186"></a>

</div>

An MCP server gives an AI agent, such as Claude Code, Codex or Cursor, tools it can call. This one lets the agent look at a video, cut and convert it, remove camera shake, package it for streaming, and record or broadcast a camera, a screen or a stream. Everything runs on your machine with FFmpeg, on the folders you allow.

<div align="center">

<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/session.webp" alt="A recording of Claude Code beside two videos. Asked to fix the shaky bike ride ride.mp4 without black edges, Claude calls system_info, probe_media, stabilize_video and extract_frames; ride_stabilized.mp4, the file it made, then plays below the original, with about 70% less shake">

*A real Claude Code session with this server, and the video it made. The session is sped up.*

</div>

> [!NOTE]
> This is an early release. Tools and their parameters may still change.

&nbsp;

## Quick start

You need [FFmpeg 5.1 or newer](https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/) on `PATH`, and [uv](https://docs.astral.sh/uv/). With [pip](#pip) or [Docker](#docker) you do not need uv. On Windows, run the commands in PowerShell, not in Command Prompt.

### Claude Code

Install the plugin in a session:

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

It asks for the folders the server may read. Then ask, for example: *"Watch demo.mp4 and tell me what is in it."* To turn on more tool groups or allow devices, run `/plugin configure gears@fast-mcp-gears` ([plugin options](https://abhitronix.github.io/fast-mcp-gears/latest/install/claude-code/#plugin-options)).

> [!IMPORTANT]
> The first session installs the dependencies, which takes a few minutes, so `/mcp` may show the `gears` server as failed. When the plugin says its dependencies are installed, run `/mcp reconnect plugin:gears:gears`. Later sessions connect on their own.

### Codex, VS Code and Cursor

Run `uvx fast-mcp-gears` once in a terminal. The first run downloads the dependencies, which on a slow connection can take a minute or two, longer than some clients wait for a server to start. When it stops printing, or prints nothing at all, press <kbd>Ctrl</kbd>+<kbd>C</kbd>.

Set the environment variable `FMM_ROOTS` to your media folder ([how](https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/#install-as-a-plugin)); the plugin does not start without it. Then install the plugin and restart the client:

- **Codex**

  ```sh
  codex plugin marketplace add abhiTronix/fast-mcp-gears
  codex plugin add gears@fast-mcp-gears
  ```

- **VS Code:** open [**Install in VS Code**](https://vscode.dev/redirect?url=vscode%3A%2F%2Fchat-plugin%2Finstall%3Fsource%3DabhiTronix%252Ffast-mcp-gears%26plugin%3Dgears) and confirm.
- **Cursor**

  ```sh
  git clone --depth 1 https://github.com/abhiTronix/fast-mcp-gears "$HOME/.cursor/plugins/local/gears"
  ```

### Other clients

To set the folder in the client's own settings instead, or for a client without plugins, run `uvx fast-mcp-gears` once as above, then add the server:

```json
{
  "mcpServers": {
    "fast-mcp-gears": {
      "command": "uvx",
      "args": ["fast-mcp-gears"],
      "env": { "FMM_ROOTS": "/path/to/media" }
    }
  }
}
```

This works in VS Code, Cursor, Copilot CLI and Claude Desktop. [Clients](https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/) names the file for each one and has the command for Codex and the ChatGPT desktop app.

If your client installs servers from the [MCP Registry](https://registry.modelcontextprotocol.io/?q=fast-mcp-gears), look for `io.github.abhiTronix/fast-mcp-gears`.

### pip

Inside a virtual environment with Python 3.11 or newer:

```sh
pip install fast-mcp-gears
```

The client's command is then that environment's Python with `-m fast_mcp_gears`.

### Docker

The image brings its own Python and FFmpeg:

```sh
docker run -i --rm --init -v /path/to/media:/media:ro -v /path/to/output:/output ghcr.io/abhitronix/fast-mcp-gears
```

Create the output folder first, or Docker makes it as root. A client starts the server with this command. [Docker](https://abhitronix.github.io/fast-mcp-gears/latest/install/docker/) also shows how to keep it running in the background. To share one server between several clients, run it [over HTTP](https://abhitronix.github.io/fast-mcp-gears/latest/install/http/).

&nbsp;

## What you can ask it

- ***"What happens in `interview.mp4`?"*** The agent probes the file, looks at a storyboard, which also lists the parts it has no picture of, then at single frames where it needs a closer look.
- ***"Cut the first ten seconds and make it a GIF."*** Or convert it, swap the audio, add a logo, put two videos side by side.
- ***"This clip is shaky, fix it."*** The agent compares the stabilizers on a short sample and runs the best one on the whole video.
- ***"Make it streamable."*** DASH or HLS in several resolutions; with the `serve` group on, played in a browser on your machine.
- ***"Record my screen for a minute"*** or ***"broadcast the camera to my RTMP server."*** Off until you allow devices and live tools.
- ***"Send the camera's picture to the machine in the next room,"*** with VidGear's NetGear. Also off by default.

Four short videos, made from real server output (click to play):

<div align="center">

| Watch a video | Fix shaky footage |
|:---:|:---:|
| [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/watch.webp" alt="An animation of a rocket launch video. Asked when the rocket lifts off, Claude first gets 16 moments of the video in one image, says that liftoff is somewhere around 19 to 23 seconds, looks at a frame every 0.2 seconds there, and answers: about 20 seconds">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/watch.mp4) | [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/ride.webp" alt="A bike ride filmed with a shaky camera. Asked to fix the shake without black edges, Claude runs stabilize_video; a white bar then slides across the ride, from the shaky picture to the stabilized one, with 70% less shake">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/ride.mp4) |
| One `storyboard` call gives Claude 16 moments in one image. It looks closer where needed, then says when the rocket lifts off. | One sentence to Claude, and `stabilize_video` takes out about 70% of the shake, with no black edges. |
| **Make it streamable** | **Watch it live** |
| [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-stream.webp" alt="An animation about a short film. Asked to package it as HLS in 720p, 480p and 360p and to serve it, Claude runs package_adaptive_stream and serve_directory. The film then plays in a browser: on a slow connection it starts at 360p, and when the connection gets faster it moves up to 720p, which a magnified mountain top shows">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-stream.mp4) | [<img src="https://raw.githubusercontent.com/abhiTronix/fast-mcp-gears/main/docs/assets/demo-live.webp" alt="An animation with a storm seen from space. Asked to show the file live on a web page over MJPEG and over WebRTC, Claude opens it as a live source and starts both pages, which then play it in a browser">](https://github.com/abhiTronix/fast-mcp-gears/blob/main/docs/assets/demo-live.mp4) |
| One HLS stream in three sizes. On a slow connection the browser starts at 360p, then moves up to 720p by itself. | A recording played as a live source on a web page, over MJPEG, then over WebRTC. |

</div>

&nbsp;

## Tools at a glance

Three groups are on by default. Turn on others with `FMM_TOOLSETS` (the plugin's `toolsets` option); see [Configuration](https://abhitronix.github.io/fast-mcp-gears/latest/configuration/). Each group's page lists every parameter.

<!-- generated by docs/gen_tools.py: edit the code, not this part -->

| Group | Default | Tools |
|---|---|---|
| [`inspect`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/inspect/) (4) | On | `system_info`, `list_ffmpeg_capabilities`, `probe_media`, `list_capture_devices` |
| [`frames`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/frames/) (8) | On | `grab_frame`, `extract_frames`, `extract_keyframes`, `frame_timeline`, `analyze_video`, `storyboard`, `capture_screenshot`, `capture_camera_snapshot` |
| [`edit`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/edit/) (12) | On | `trim_video`, `video_to_gif`, `generate_test_video`, `extract_audio`, `replace_audio`, `images_to_video`, `transcode_video`, `stabilize_video`, `remove_silence`, `compose_videos`, `add_watermark`, `package_adaptive_stream` |
| [`live`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/live/) (8) | Off | `open_source`, `read_frames`, `start_recording`, `monitor_stream`, `start_restream`, `start_live_adaptive_stream`, `record_screen`, `start_virtual_camera` |
| [`serve`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/serve/) (3) | Off | `serve_directory`, `start_preview_server`, `start_webrtc_server` |
| [`network`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/network/) (4) | Off | `start_netgear_sender`, `start_netgear_receiver`, `start_netgear_async`, `generate_netgear_keys` |
| [`expert`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/expert/) (2) | Off | `run_ffmpeg`, `decode_custom` |
| [`sessions`](https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/) (3) | Always on | `get_session`, `list_sessions`, `close_session` |

<!-- end of generated part -->

> [!NOTE]
> The `expert` group also needs `FMM_ALLOW_RAW_FFMPEG=1`. [Prompts](https://abhitronix.github.io/fast-mcp-gears/latest/prompts/) are short recipes that chain these tools for common jobs, such as watching a video or fixing shaky footage. The plugin also brings a [skill](https://abhitronix.github.io/fast-mcp-gears/latest/prompts/#skill), `watch-video`, that the agent uses by itself when you ask about a video. If you added only the server, `npx skills add abhiTronix/fast-mcp-gears` adds it.

&nbsp;

## Safety

- **Files:** the server reads only under `FMM_ROOTS` and writes only under `FMM_OUTPUT_DIR`, and never replaces a file unless asked.
- **Addresses:** URLs on private, loopback and cloud-metadata addresses are refused unless you allow them, and FFmpeg cannot be pointed at local files through a remote playlist.
- **Off by default:** cameras, screens and microphones (`FMM_ALLOW_DEVICES`); the `live`, `serve`, `network` and `expert` groups.
- **Secrets:** a tool call names a stream key, never contains it. Keys, HTTP tokens and URL passwords are replaced with `***` in every result, error and log line.

> [!NOTE]
> Read [Safety](https://abhitronix.github.io/fast-mcp-gears/latest/safety/) for the limits, and [PRIVACY.md](https://github.com/abhiTronix/fast-mcp-gears/blob/main/PRIVACY.md) for what the server reads, keeps and sends. Report a vulnerability as [SECURITY.md](https://github.com/abhiTronix/fast-mcp-gears/blob/main/SECURITY.md) says, not in a public issue.

&nbsp;

## Documentation

The full guide is at **[abhitronix.github.io/fast-mcp-gears](https://abhitronix.github.io/fast-mcp-gears/)**.

| Page | What it covers |
|---|---|
| [Get started](https://abhitronix.github.io/fast-mcp-gears/latest/install/) | Requirements and setup for every client |
| [Tools](https://abhitronix.github.io/fast-mcp-gears/latest/tools/) | Every tool and parameter, and [how they work](https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/) |
| [Configuration](https://abhitronix.github.io/fast-mcp-gears/latest/configuration/) | The `FMM_*` environment variables |
| [Performance](https://abhitronix.github.io/fast-mcp-gears/latest/performance/) | Measured speeds and what images cost in tokens |
| [Troubleshooting](https://abhitronix.github.io/fast-mcp-gears/latest/troubleshooting/) | Common errors, Windows, WSL and FFmpeg builds |
| [Changelog](https://abhitronix.github.io/fast-mcp-gears/latest/changelog/) | What changed in each version |

&nbsp;

## Contributing

Bug reports and pull requests are welcome. [Contributing](https://abhitronix.github.io/fast-mcp-gears/latest/contributing/) covers the setup with uv, the tests, the code style and how the tool reference is generated. Everyone taking part follows the [code of conduct](https://github.com/abhiTronix/fast-mcp-gears/blob/main/CODE_OF_CONDUCT.md).

&nbsp;

## License

[Apache-2.0](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE).

Built on [VidGear](https://github.com/abhiTronix/vidgear), [DeFFcode](https://github.com/abhiTronix/deffcode), [FFmpeg](https://ffmpeg.org), [OpenCV](https://opencv.org) and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
