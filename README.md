<img src="docs/assets/banner.webp" alt="Fast MCP Gears: video tools for AI agents">

# Fast MCP Gears

<!-- mcp-name: io.github.abhiTronix/fast-mcp-gears -->

**Video tools for AI agents.** Watch, edit, package and stream video from any Model Context Protocol (MCP) client. Fast, local, no cloud.

> [!NOTE]
> **Early development.** An agent can probe, watch, analyse, edit and package local files, and read public URLs (HLS included). With the `live` and `serve` groups on, it can also open cameras, screens and streams, record and broadcast them, and show them in a browser. The `network` group sends pictures between machines, and the server can also run over [HTTP](#over-http) on your own machine or network.

**Get started:** [Claude Code plugin](#use-as-a-claude-code-plugin) · [other MCP clients](#use-with-an-mcp-client) · [Docker](#docker) · [tools](#tools) · [configuration](#configuration) · [safety](#safety)

## Requirements

- Python 3.11+
- FFmpeg 5.1 or newer on `PATH`, or set `FMM_FFMPEG` to the binary. The server checks FFmpeg at startup and exits if it is missing.
- **Windows:** install FFmpeg with WinGet, Chocolatey or Scoop.
- **WSL:** screen capture needs a Python with `os.memfd_create`. The one from your distribution has it; the one uv downloads may not.

Or run it in [Docker](#docker), which brings its own Python and FFmpeg.

## Install

To use the server only as a Claude Code plugin, skip this section and go to [Use as a Claude Code plugin](#use-as-a-claude-code-plugin).

1. Clone the repository:

   ```sh
   git clone https://github.com/abhiTronix/fast-mcp-gears.git
   cd fast-mcp-gears
   ```

2. Install it with **one** of these tools:

   - **[uv](https://docs.astral.sh/uv/) (recommended):** `uv sync`. It creates `.venv` and installs the exact versions pinned in [`uv.lock`](uv.lock), plus the `dev` group.
   - **pip:** `pip install .`, inside a virtual environment. It installs the newest versions that [`pyproject.toml`](pyproject.toml) allows.

   `start_webrtc_server` and `start_netgear_async` also need the `live` extra, about 145 MB on disk: `uv sync --extra live` or `pip install ".[live]"`. The plugin includes it.

3. [Connect your MCP client](#use-with-an-mcp-client).

## Use as a Claude Code plugin

This repository is also a Claude Code plugin and its own marketplace. It needs [uv](https://docs.astral.sh/uv/) and FFmpeg on `PATH`.

### Install the plugin

From a Claude Code session:

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

Or from your shell:

```sh
claude plugin install gears --marketplace abhiTronix/fast-mcp-gears \
  --config media_roots=/path/to/media
```

### Plugin options

The plugin asks for these settings. Each one sets the variable described in [Configuration](#configuration). Change them later with `/plugin configure gears@fast-mcp-gears`.

| Option | Default | Sets |
|---|---|---|
| `media_roots` | (required) | `FMM_ROOTS` |
| `toolsets` | `inspect,frames,edit` | `FMM_TOOLSETS` |
| `allow_devices` | `false` | `FMM_ALLOW_DEVICES` |
| `allow_private_urls` | `false` | `FMM_ALLOW_PRIVATE_URLS` |

### First start

The first session installs the server's locked dependencies (about 455 MB of downloads and cache), which can take several minutes. Claude Code holds your first prompt until the install ends; press <kbd>Esc</kbd> to take the prompt back.

> [!IMPORTANT]
> Claude Code's 30-second MCP startup limit usually passes before the install ends, so `/mcp` shows the `gears` server as failed. When the plugin reports that its dependencies are installed, run:
>
> ```text
> /mcp reconnect plugin:gears:gears
> ```

Later sessions connect on their own.

The Claude Desktop app does not load plugins in WSL sessions; use [`claude mcp add`](#claude-code-without-the-plugin) there.

## Use with an MCP client

The server speaks MCP over stdio, or [over HTTP](#over-http). Use the command that matches how you installed it.

### Claude Code without the plugin

With uv:

```sh
claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
  uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
```

With pip:

```sh
claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
  /path/to/venv/bin/python -m fast_mcp_gears
```

### Codex

The Codex CLI, its IDE extension and the ChatGPT desktop app share one configuration. With uv:

```sh
codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- \
  uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
```

With pip, end the command with `/path/to/venv/bin/python -m fast_mcp_gears` instead.

Then add two lines to its entry in `~/.codex/config.toml`. By default Codex gives a server 10 seconds to start and a tool call 60 seconds to finish, but a call here may wait for its job up to `FMM_MAX_SYNC_SECONDS` (120):

```toml
[mcp_servers.fast-mcp-gears]
# keep the command and args lines that are already here
startup_timeout_sec = 60
tool_timeout_sec = 180
```

### Clients configured with JSON

Put the server into the client's file:

| Client | File |
|---|---|
| VS Code (Copilot) and Copilot CLI | `~/.copilot/mcp-config.json`, or `.mcp.json` in the workspace folder |
| Cursor | `~/.cursor/mcp.json`, or `.cursor/mcp.json` in the project |
| Claude Desktop | `claude_desktop_config.json`, opened from **Settings → Developer → Edit Config** |

With uv:

```json
{
  "mcpServers": {
    "fast-mcp-gears": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/fast-mcp-gears", "fast-mcp-gears"],
      "env": { "FMM_ROOTS": "/path/to/media" }
    }
  }
}
```

With pip:

```json
{
  "mcpServers": {
    "fast-mcp-gears": {
      "command": "/path/to/venv/bin/python",
      "args": ["-m", "fast_mcp_gears"],
      "env": { "FMM_ROOTS": "/path/to/media" }
    }
  }
}
```

Use the full path to the virtual environment's Python, because clients do not activate it. On Windows that is `C:\path\to\venv\Scripts\python.exe`, with each backslash doubled in JSON.

### Over HTTP

Over stdio, the client starts the server and all jobs end with it. Over HTTP you start the server yourself: several clients can share it, and jobs go on while no client is connected.

1. Start the server with a port and a token. With pip, the last line is `/path/to/venv/bin/python -m fast_mcp_gears`.

   ```sh
   export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
   FMM_ROOTS=/path/to/media FMM_HTTP_PORT=8765 \
     uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
   ```

2. Connect a client to `http://127.0.0.1:8765/mcp` with that token. For Claude Code:

   ```sh
   claude mcp add --transport http fast-mcp-gears http://127.0.0.1:8765/mcp \
     --header "Authorization: Bearer $FMM_HTTP_TOKEN"
   ```

To read a result later, start the job with `background=true`, keep its `session_id`, and call `get_session` with the same token. A job without `background=true` stops when its call is cancelled or its connection breaks.

`FMM_HTTP_TOKEN` takes several tokens, separated by commas. Each one is a separate user who cannot see or close the sessions of the others. Files are shared: every user can read the media folders and all outputs.

> [!WARNING]
> The server has no TLS, so a token sent over a network can be read on the way. Keep the default address `127.0.0.1`, or put an HTTPS reverse proxy or an SSH tunnel in front. With any other `FMM_BIND_HOST`, the server does not start over HTTP without a token.

## Docker

The image holds Python, FFmpeg and the server, for work that should go on without you: a script, a scheduled task or an agent starts a job, and anyone with the token collects it later. Build it from a clone of this repository:

```sh
docker build -t fast-mcp-gears .
```

Media is mounted read-only at `/media` and results go to `/output`. With `--user`, the files belong to you. Create the output folder first, or Docker makes it as root.

**In the background, over [HTTP](#over-http):**

```sh
export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
docker run -d --name fast-mcp-gears --init --restart unless-stopped \
  --user "$(id -u):$(id -g)" -p 127.0.0.1:8765:8765 \
  -v /path/to/media:/media:ro -v /path/to/output:/output \
  -e FMM_HTTP_PORT=8765 -e FMM_HTTP_TOKEN fast-mcp-gears
```

Connect a client to `http://127.0.0.1:8765/mcp` with the token, and start jobs with `background=true`. `docker stop` ends running jobs without leaving partial files, but jobs and results live in memory: after a restart only the finished files are there.

**For one client, over stdio:** use `docker` as the command. The container and its jobs end with the client.

```json
{
  "mcpServers": {
    "fast-mcp-gears": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "--init", "-v", "/path/to/media:/media:ro", "-v", "/path/to/output:/output", "fast-mcp-gears"]
    }
  }
}
```

The container runs as user 1000; add `--user` as above if yours is another one.

- **Settings:** pass any variable from [Configuration](#configuration) with `-e`. The image sets `FMM_MAX_JOBS=2`, because the server cannot see a limit set with `--cpus`; raise it to suit.
- **Devices:** there is no camera, screen or microphone in the container, and their tools are off. Network sources work; cameras in your own network need `FMM_ALLOW_PRIVATE_URLS=1`.
- **Not included:** GPU encoding, and the `live` extra for WebRTC and `NetGear_Async`.

## Tools

Tools come in groups, enabled with [`FMM_TOOLSETS`](#configuration). A `source` is a file under `FMM_ROOTS` or an `http(s)`, `rtsp(s)`, `rtmp(s)` or `srt` URL; outputs are paths relative to `FMM_OUTPUT_DIR`.

### `inspect`

Read-only facts about the server, its FFmpeg and your media.

| Tool | What it does |
|---|---|
| `system_info` | Versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and build flags, which video encoders work on this machine (and why the others do not), hardware accelerators, optional backends, display availability, enabled toolsets, readable roots, output directory and limits. Call it first. |
| `list_ffmpeg_capabilities` | What this FFmpeg build supports: `encoders`, `decoders`, `demuxers`, `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`, with an optional substring filter. |
| `probe_media` | Resolution, fps, codec and profile, duration, frame count, bitrates, rotation, SAR/DAR, colour/HDR, field order and audio; `detail="full"` adds every stream, tags, chapters and programs. `warnings` say what needs fixing (interlaced, anamorphic, HDR, …). |
| `list_capture_devices` | Cameras and monitors with the index to capture from. |

### `frames`

Images for the model.

| Tool | What it does |
|---|---|
| `grab_frame` | One frame at `at_sec`, resized to `max_dim`; optionally saved at full size. |
| `extract_frames` | Frames at explicit `timestamps`, every `every_sec` seconds, or `count` evenly spaced, returned as one labelled contact sheet (default), separate images, or JPEG files. |
| `extract_keyframes` | The first keyframes after `start`, as a contact sheet, images or files. Fast, because nothing else is decoded. |
| `storyboard` | A whole video in one image: pictures from every scene, labelled with scene number and time, plus the list of scenes. The cheapest way for a model to watch a video. |
| `analyze_video` | Scene cuts, black and frozen parts, variable frame rate, and GOP structure (keyframe distance, I/P/B counts), as numbers. |
| `frame_timeline` | Timestamp, type and keyframe flag of single frames, in pages. |
| `capture_screenshot` | A monitor or a region of it. Only with `FMM_ALLOW_DEVICES=1`. |
| `capture_camera_snapshot` | One picture from a camera. Only with `FMM_ALLOW_DEVICES=1`. |

### `edit`

Each tool is a [job](#long-jobs) and returns its file as a resource link.

| Tool | What it does |
|---|---|
| `trim_video` | Cut `[start, end)`: stream copy by default, frame-exact re-encode with `accurate=true`. |
| `video_to_gif` | Looping, palette-optimised GIF from part of a video. |
| `generate_test_video` | Synthetic H.264 clip (`testsrc2`, `smptebars`, `mandelbrot`, `life`, `sierpinski`, `gradients`), optionally with a tone. |
| `extract_audio` | The audio track, copied or encoded to AAC, MP3, Opus, FLAC or WAV. |
| `replace_audio` | Swap a video's audio for another track, with an optional offset. |
| `images_to_video` | An image sequence (`img_%03d.png` or a glob) or a single still, with optional typed filters. |
| `transcode_video` | Convert codec (H.264, HEVC, AV1, VP9 or copy), quality or bitrate, container and audio, with typed filters and optional hardware encoding (`nvenc`, `vaapi`, `qsv`). `nvenc` also decodes on the GPU where it can. |
| `stabilize_video` | Remove camera shake with VidGear's ASW or Kalman stabilizer, or FFmpeg's vid.stab (files only, needs an FFmpeg built with libvidstab), keeping audio in sync. |
| `compose_videos` | Side by side, stacked, grid, picture-in-picture, or joined with crossfades. |
| `add_watermark` | A logo over the whole video, with position, size and opacity. |
| `package_adaptive_stream` | A DASH or HLS folder (manifest and segments) from a video file, in one or more resolutions. |

Hardware encoding needs an FFmpeg build, a GPU and a driver that support it. `system_info` tries each hardware encoder and reports `ok` or the reason it cannot be used, such as a missing driver. `transcode_video` makes the same check first and refuses with that reason; it never switches to the CPU on its own.

### `live`

Live sources and broadcasts. Off by default: add `live` to [`FMM_TOOLSETS`](#configuration). Every tool except `read_frames` and `monitor_stream` starts a [live session](#live-sessions).

| Tool | What it does |
|---|---|
| `open_source` | Open a stream, a file at normal speed, `{"camera": 0}`, a Raspberry Pi camera (`{"pi_camera": 0}`, with libcamera `controls`), `{"screen": 1}` or a test picture (`{"pattern": "testsrc2"}`) and keep it open, optionally resized and stabilized. Pictures only, no sound. |
| `read_frames` | What an open source shows right now: one frame, or several over time as a contact sheet or images. |
| `monitor_stream` | Watch a stream for some seconds and report real frame rate, stalls, reconnects, and black or frozen picture, plus the last frame. |
| `start_recording` | Record a stream with its audio (copied, or encoded to H.264), or an open source, optionally with a microphone. |
| `record_screen` | Record a monitor or a region of it, optionally with a microphone. Only with `FMM_ALLOW_DEVICES=1`. |
| `start_virtual_camera` | Show an open source as a camera that other programs on this machine can use. Only on Linux with the [v4l2loopback](https://github.com/umlaeute/v4l2loopback) kernel module, and only with `FMM_ALLOW_DEVICES=1`. |
| `start_restream` | Broadcast a source or an open source to an `rtmp(s)`, `rtsp(s)`, `srt` or `udp` address as H.264 and AAC. |
| `start_live_adaptive_stream` | A live HLS or DASH folder that always holds the last few segments, in one or more resolutions. |

Stream keys never go into a tool call. Set `FMM_SECRET_YOUTUBE=<key>` on the server and pass `stream_key_ref: "YOUTUBE"`; the key is added to the end of the URL, or where the URL says `{key}`.

### `serve`

Small web servers on this machine. Off by default: add `serve` to [`FMM_TOOLSETS`](#configuration).

| Tool | What it does |
|---|---|
| `serve_directory` | Serve a folder of the output directory, so that a player can open its DASH or HLS stream. Returns the manifest URLs. |
| `start_preview_server` | A web page with the live picture. From an open source: MJPEG, for any number of viewers. From a file or URL: MJPEG or low-latency H.264, for one viewer. |
| `start_webrtc_server` | A web page with an open source over WebRTC: less delay and bandwidth than MJPEG, for several viewers, in VP8 or H.264. Viewers outside your network need `ice_servers` (STUN/TURN). Needs the [`live` extra](#install). |

Current Chrome and Safari play an HLS manifest URL directly; VLC and FFmpeg play both formats.

### `network`

Send the pictures of an open source to another machine with VidGear's [NetGear](https://abhitronix.github.io/vidgear/latest/gears/netgear/), without sound. Off by default: add `network` to [`FMM_TOOLSETS`](#configuration), together with `live`.

| Tool | What it does |
|---|---|
| `start_netgear_receiver` | Listen for pictures. Its session works like one from `open_source`: look at it, record it, broadcast it or show it in a browser. Several senders become one grid. |
| `start_netgear_sender` | Send an open source to one or several receivers, as JPEG or raw, directly or through an SSH tunnel. |
| `start_netgear_async` | The same, one to one, for programs that use VidGear's `NetGear_Async` (0.3.8 or newer). Needs the [`live` extra](#install). |
| `generate_netgear_keys` | Make the keys for encrypted connections (`secure`). |

Start the receiver first, then the sender with the same `pattern`, `protocol` and `secure`. A receiver listens on `FMM_BIND_HOST`, so to reach it from another machine set that to its network address; the sender needs `FMM_ALLOW_PRIVATE_URLS=1` for an address in your own network.

For `secure`, call `generate_netgear_keys` on one machine and copy the folder it names to the same place on the other. Without `secure`, pictures go unencrypted, and anyone who can reach the port can send to it.

`ssh_tunnel` uses your `ssh` command and only logs in with keys that work without a question (an agent or `~/.ssh/config`). It is not available on Windows.

### `expert`

FFmpeg with options the model writes itself. Registered only when `expert` is in [`FMM_TOOLSETS`](#configuration) **and** `FMM_ALLOW_RAW_FFMPEG=1`. Read the note on [raw FFmpeg](#safety) first.

| Tool | What it does |
|---|---|
| `run_ffmpeg` | Run FFmpeg on checked inputs with any options and filter graph, to one output file. Without an output it returns the log, for filters that measure. |
| `decode_custom` | See the first pictures of a filter graph as a contact sheet, without writing a file. |

### Long jobs

The `edit` tools, `analyze_video` and `storyboard` report progress and return their result when they finish. A run that takes longer than `FMM_MAX_SYNC_SECONDS` keeps going and returns a `session_id` instead. The newer tools also take `background=true` to return one at once.

| Tool | What it does |
|---|---|
| `get_session` | Status, progress, and the result once the job is completed. |
| `list_sessions` | Queued, running and recently finished jobs. |
| `close_session` | Cancel a job, or drop a finished one. |

These three are always available. A running job never expires; a finished one is kept for `FMM_SESSION_TTL` seconds after you last looked at it. Output appears under its final name only when it is complete, so a failed or cancelled job leaves no partial file and does not damage a file it was going to replace. Jobs stop when the server stops; over [HTTP](#over-http) they outlive the connection.

### Live sessions

A live session returns its `session_id` as soon as it runs, and uses the same three tools. `close_session` is its normal end: a recording is finished and kept, a broadcast stops, a web server goes away.

A session also ends by itself when its source ends, after `max_duration` if you set one, after `FMM_MAX_LIVE_SECONDS`, or when nothing has used it for `FMM_SESSION_TTL` seconds. Recordings, broadcasts and viewers count as use of the source they read. When the server stops, recordings in progress are finished first.

### Prompts

| Prompt | What it does |
|---|---|
| `watch_video` | Probe, storyboard, look closer, summarise. |
| `fix_shaky_footage` | Compare the stabilizers on a short sample, then run the best one on the whole video. |
| `make_streamable` | Choose a format and renditions, then package the video for DASH or HLS. |
| `go_live` | Check a source, show what viewers will see, ask for confirmation, then broadcast it. Needs the `live` group. |

### Resources

| URI | Content |
|---|---|
| `fmm://system` | Same as `system_info`, as JSON |
| `fmm://sessions` | Same as `list_sessions`, as JSON |
| `fmm://sessions/{id}` | One job or live session, as JSON |
| `fmm://sessions/{id}/frame.jpg` | The newest picture of an open source |
| `fmm://outputs/{path}` | A file the server wrote (up to 64 MiB) |

Clients that support subscriptions hear about changes to the session resources, at most once a second.

## Configuration

All settings come from environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `FMM_ROOTS` | current directory | Directories inputs may be read from, separated by `os.pathsep` (`:` on Linux/macOS, `;` on Windows) |
| `FMM_OUTPUT_DIR` | `<first root>/fmm-output` | The directory the server writes files to |
| `FMM_HTTP_PORT` | – | Serve [over HTTP](#over-http) on this port instead of stdio |
| `FMM_HTTP_TOKEN` | – | Bearer tokens for HTTP, at least 16 characters each, separated by commas. Required when `FMM_HTTP_PORT` is set and `FMM_BIND_HOST` is not a loopback address. |
| `FMM_FFMPEG` | `ffmpeg` on `PATH` | FFmpeg binary |
| `FMM_TOOLSETS` | `inspect,frames,edit` | Enabled tool groups: `inspect`, `frames`, `edit`, `live`, `serve`, `network`, `expert` |
| `FMM_ALLOW_PRIVATE_URLS` | `0` | Allow URL sources and broadcast destinations on private, loopback or link-local addresses (LAN cameras need `1`) |
| `FMM_ALLOW_DEVICES` | `0` | Allow cameras, screen capture and microphones |
| `FMM_ALLOW_RAW_FFMPEG` | `0` | Allow the `expert` group, which also has to be in `FMM_TOOLSETS` |
| `FMM_BIND_HOST` | `127.0.0.1` | Address that the HTTP transport, the preview and streaming servers and the NetGear receivers listen on |
| `FMM_MAX_SYNC_SECONDS` | `120` | How long a tool call waits for its job before it returns a `session_id` |
| `FMM_MAX_JOBS` | half the CPUs | Jobs running at the same time; more are queued |
| `FMM_MAX_SESSIONS` | `8` | Live sessions and queued and running jobs together; more are refused |
| `FMM_SESSION_TTL` | `600` | Seconds a finished job's result is kept after the last look, and an unused live session stays open |
| `FMM_MAX_LIVE_SECONDS` | `7200` | Longest life of a live session; raise it for longer broadcasts or recordings |
| `FMM_SECRET_<NAME>` | – | Stream keys and passwords, at least 8 characters. Tools take a reference (`<NAME>`), never the raw secret. |

## Safety

- **Paths:** inputs, and every file an image pattern matches, must resolve (symlinks followed) inside `FMM_ROOTS`; outputs go only under `FMM_OUTPUT_DIR` and never overwrite unless asked. The `network` group also keeps its keys and sockets in `~/.fast-mcp-gears`, readable by your user only; secret keys are never returned.
- **URLs:** only `http(s)`, `rtsp(s)`, `rtmp(s)` and `srt` sources. Hosts that resolve to private, loopback, link-local or cloud-metadata addresses are refused unless `FMM_ALLOW_PRIVATE_URLS=1`. Pseudo-protocols such as `file:`, `concat:` and `data:` are blocked, and FFmpeg gets a per-scheme protocol whitelist, so a remote playlist cannot read local files. The check runs before FFmpeg opens the URL, so a host that changes its address afterwards (DNS rebinding) or an HTTP redirect can still lead FFmpeg to a private address.
- **Local playlists:** HLS, DASH, IMF and concat files under the roots are refused as sources, whatever their name, because their entries could point outside the roots.
- **Broadcasts:** `start_restream` sends the picture to the address it is given, stream key included. Let your client ask before it runs, as the tool is marked destructive and open-world.
- **HTTP transport:** it needs a token on any address that other machines can reach, and refuses requests from web pages of other sites. Pages on `localhost` count as this site whatever their port, so without a token a page from another local web app can reach the server; set a token when you run untrusted local web apps. Session handles belong to the token that made them.
- **NetGear:** a sender sends the picture to the address it is given and is marked destructive and open-world, like a broadcast. Use `secure`, and `allowed_ips` on the receiver, on networks you do not trust.
- **Raw FFmpeg:** the `expert` tools check inputs and outputs like all others and refuse options, formats and filters known to open files or addresses. These checks stop mistakes; they are not a sandbox, because FFmpeg has too many ways to open a file. Turn the group on only for a model and sources you trust.
- **Web servers:** they listen on `127.0.0.1` unless `FMM_BIND_HOST` says otherwise. With another address, anyone who can reach it can open a preview page; there is no password. Served folders have an unguessable address, and requests from foreign host names or other sites' pages are refused. WebRTC pictures go over UDP on all network interfaces, but only to viewers who could open the page. Everyone who opens it can read its TURN password.
- **Devices:** cameras, screens and microphones work only with `FMM_ALLOW_DEVICES=1`.
- **Filters:** tools take a typed list of filter operations (scale, crop, rotate, text, …), validated and escaped by one compiler. Only the `expert` group takes raw FFmpeg options.
- **Secrets:** every `FMM_SECRET_*` value, every `FMM_HTTP_TOKEN` and any `user:pass@` in a URL is replaced with `***` in all tool results and errors, including FFmpeg output, and in the server's log.

See [PRIVACY.md](PRIVACY.md) for what the server reads, keeps and sends.

## Performance

Measured on 2026-12-16 with a 30-second 1080p test clip on a laptop CPU (Core i7-13620H, WSL2, FFmpeg 6.1, no GPU). Run [`benchmarks/bench.py`](benchmarks/bench.py) for your own numbers.

| Transcode to H.264 (`veryfast`) | Frames per second | Used by |
|---|---|---|
| One FFmpeg process | 250 | `transcode_video` and most `edit` tools |
| Through Python as BGR frames | 146 | `stabilize_video` with ASW or Kalman, before its own work |
| Through Python as YUV frames | 213 | No tool yet, for comparison |

`grab_frame` takes about 0.3 seconds, at the start or the end of the clip.

A contact sheet costs a model far less than separate pictures, because its tiles are smaller. Image tokens for `extract_frames`, by Claude's rule of one token for each 28×28 pixels:

| Frames | Contact sheet (default) | `return_as="images"` |
|---|---|---|
| 4 | 299 | 3,108 |
| 9 | 700 | 6,993 |
| 16 | 777 | 12,432 |

## Development

With uv:

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
```

With pip 25.1 or later:

```sh
pip install -e . --group dev
pytest
ruff check
ruff format --check
```

The code follows PEP 8 with lines of up to 99 characters (72 for docstrings and comments); `ruff format` lays it out and `ruff check` enforces the rest.

Tests generate every media clip with FFmpeg's `lavfi` at session start; no binary fixtures are stored in git. `FMM_TEST_NETWORK=1` also runs a test against a public HLS stream; screen and camera tests run only when a display or `/dev/video0` is present, and the WebRTC and `NetGear_Async` tests only with the `live` extra. `FMM_TEST_MEDIAMTX=127.0.0.1` also broadcasts to a [MediaMTX](https://github.com/bluenviron/mediamtx) server on its default ports:

```sh
docker run --rm -p 1935:1935 -p 8554:8554 -p 8890:8890/udp -e MTX_RTSPTRANSPORTS=tcp bluenviron/mediamtx
```

The documentation site is built with [Zensical](https://zensical.org) from [`docs/`](docs/). Its tool and prompt tables are made from the server's schemas: after changing a tool, run `uv run python docs/gen_tools.py` on Linux and commit the pages it changes; a test fails until you do.

```sh
uv run --group docs zensical serve          # preview at http://localhost:8000
uv run --group docs zensical build --strict  # what CI runs
```

## License

[Apache-2.0](LICENSE). Built on [VidGear](https://github.com/abhiTronix/vidgear), [DeFFcode](https://github.com/abhiTronix/deffcode), FFmpeg and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
