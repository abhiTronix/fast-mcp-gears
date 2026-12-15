# fast-mcp-gears

A high-performance Model Context Protocol (MCP) server for real-time video and audio processing, powered by the [VidGear](https://github.com/abhiTronix/vidgear) Python framework and [DeFFcode](https://github.com/abhiTronix/deffcode).

> **Status: early development.** An agent can probe, view and convert local files and public URLs (HLS included). Long-running jobs with progress, analysis and live sessions are coming next.

## Requirements

- Python 3.11+
- FFmpeg on `PATH`, or set `FMM_FFMPEG` to the binary. On Windows, install it with WinGet, Chocolatey or Scoop and point `FMM_FFMPEG` at the real `ffmpeg.exe`, not a package-manager shim. The server checks FFmpeg at startup and exits if it is missing.

## Install

```sh
git clone https://github.com/abhiTronix/fast-mcp-gears.git
cd fast-mcp-gears
uv sync                     # or: pip install -e .
```

[uv](https://docs.astral.sh/uv/) installs the exact versions pinned in `uv.lock`, plus the `dev` group.

## Use as a Claude Code plugin

This repository is also a Claude Code plugin and its own marketplace. With [uv](https://docs.astral.sh/uv/) and FFmpeg on `PATH`, install it from a Claude Code session:

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

Or from your shell:

```sh
claude plugin install gears --marketplace abhiTronix/fast-mcp-gears \
  --config media_roots=/path/to/media
```

The plugin asks for these settings; change them later with `/plugin configure gears@fast-mcp-gears`:

| Option | Default | Sets |
|---|---|---|
| `media_roots` | (required) | `FMM_ROOTS` |
| `toolsets` | `inspect,frames,edit` | `FMM_TOOLSETS` |
| `allow_devices` | `false` | `FMM_ALLOW_DEVICES` |
| `allow_private_urls` | `false` | `FMM_ALLOW_PRIVATE_URLS` |

The first session installs the server's locked dependencies (about 325 MB of downloads and cache), which can take several minutes. Claude Code's 30-second MCP startup limit usually passes first, so `/mcp` shows the `gears` server as failed while the install continues. When the plugin reports that its dependencies are installed, run:

```text
/mcp reconnect plugin:gears:gears
```

Later sessions connect on their own. Claude Code holds your first prompt until the install ends; press `Esc` to take the prompt back.

The Claude Desktop app does not load plugins in WSL sessions; use the `claude mcp add` command below there.

## Use with an MCP client

The server speaks MCP over stdio. For Claude Code without the plugin:

```sh
claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
  uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
```

For other clients, run `uv run --directory /path/to/fast-mcp-gears fast-mcp-gears` (or, in an activated environment, `fast-mcp-gears`) as a stdio server.

## Tools

Tools come in groups, enabled with `FMM_TOOLSETS`. A `source` is a file under `FMM_ROOTS` or an `http(s)`, `rtsp(s)`, `rtmp(s)` or `srt` URL; outputs are paths relative to `FMM_OUTPUT_DIR`.

**`inspect`** (read-only)

| Tool | What it does |
|---|---|
| `system_info` | Versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and build flags, hardware accelerators, optional backends, display availability, enabled toolsets, readable roots, output directory and limits. Call it first. |
| `list_ffmpeg_capabilities` | What this FFmpeg build supports: `encoders`, `decoders`, `demuxers`, `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`, with an optional substring filter. |
| `probe_media` | Resolution, fps, codec and profile, duration, frame count, bitrates, rotation, SAR/DAR, colour/HDR, field order and audio; `detail="full"` adds every stream, tags, chapters and programs. `warnings` say what needs fixing (interlaced, anamorphic, HDR, …). |
| `list_capture_devices` | Cameras and monitors with the index to capture from. |

**`frames`** (images for the model)

| Tool | What it does |
|---|---|
| `grab_frame` | One frame at `at_sec`, resized to `max_dim`; optionally saved at full size. |
| `extract_frames` | Frames at explicit `timestamps`, every `every_sec` seconds, or `count` evenly spaced, returned as one labelled contact sheet (default), separate images, or JPEG files. |
| `capture_screenshot` | A monitor or a region of it. Only with `FMM_ALLOW_DEVICES=1`. |
| `capture_camera_snapshot` | One picture from a camera. Only with `FMM_ALLOW_DEVICES=1`. |

**`edit`** (each runs one FFmpeg process and returns the file as a resource link)

| Tool | What it does |
|---|---|
| `trim_video` | Cut `[start, end)`: stream copy by default, frame-exact re-encode with `accurate=true`. |
| `video_to_gif` | Looping, palette-optimised GIF from part of a video. |
| `generate_test_video` | Synthetic H.264 clip (`testsrc2`, `smptebars`, `mandelbrot`, `life`, `sierpinski`, `gradients`), optionally with a tone. |
| `extract_audio` | The audio track, copied or encoded to AAC, MP3, Opus, FLAC or WAV. |
| `replace_audio` | Swap a video's audio for another track, with an optional offset. |
| `images_to_video` | An image sequence (`img_%03d.png` or a glob) or a single still, with optional typed filters. |

Edit tools run synchronously and stop after `FMM_MAX_SYNC_SECONDS`; a failed or timed-out run leaves no partial file.

**Resources**

| URI | Content |
|---|---|
| `fmm://system` | Same as `system_info`, as JSON |
| `fmm://outputs/{path}` | A file the server wrote (up to 64 MiB) |

## Configuration

All settings come from environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `FMM_ROOTS` | current directory | Directories inputs may be read from, separated by `os.pathsep` (`:` on Linux/macOS, `;` on Windows) |
| `FMM_OUTPUT_DIR` | `<first root>/fmm-output` | The only directory the server writes to |
| `FMM_FFMPEG` | `ffmpeg` on `PATH` | FFmpeg binary |
| `FMM_TOOLSETS` | `inspect,frames,edit` | Enabled tool groups: `inspect`, `frames`, `edit`, `live`, `serve`, `network`, `expert` |
| `FMM_ALLOW_PRIVATE_URLS` | `0` | Allow URL sources on private, loopback or link-local addresses (LAN cameras need `1`) |
| `FMM_ALLOW_DEVICES` | `0` | Allow cameras, screen capture and microphones |
| `FMM_ALLOW_RAW_FFMPEG` | `0` | Enable the `expert` group |
| `FMM_BIND_HOST` | `127.0.0.1` | Host for preview and streaming servers |
| `FMM_MAX_SESSIONS` / `FMM_SESSION_TTL` / `FMM_MAX_SYNC_SECONDS` / `FMM_MAX_JOBS` | 8 / 600 / 120 / CPUs÷2 | Limits |
| `FMM_SECRET_<NAME>` | – | Stream keys and passwords. Tools take a reference (`<NAME>`), never the raw secret. |

## Safety

- **Paths:** inputs must resolve (symlinks followed) inside `FMM_ROOTS`; outputs go only under `FMM_OUTPUT_DIR` and never overwrite unless asked.
- **URLs:** only `http(s)`, `rtsp(s)`, `rtmp(s)` and `srt` sources. Hosts that resolve to private, loopback, link-local or cloud-metadata addresses are refused unless `FMM_ALLOW_PRIVATE_URLS=1`. Pseudo-protocols such as `file:`, `concat:` and `data:` are blocked, and FFmpeg gets a per-scheme protocol whitelist, so a remote playlist cannot read local files.
- **Local playlists:** HLS, DASH and concat files under the roots are refused as sources, because their entries could point outside the roots.
- **Filters:** tools take a typed list of filter operations (scale, crop, rotate, text, …), validated and escaped by one compiler. No raw FFmpeg strings unless `FMM_ALLOW_RAW_FFMPEG=1`.
- **Secrets:** every `FMM_SECRET_*` value and any `user:pass@` in a URL is replaced with `***` in all tool results and errors, including FFmpeg output.

## Development

```sh
uv run pytest
uv run ruff check
```

With pip instead: `pip install -e . --group dev`, then `pytest` and `ruff check` (pip 25.1+).

Tests generate every media clip with FFmpeg's `lavfi` at session start; no binary fixtures are stored in git. `FMM_TEST_NETWORK=1` also runs a test against a public HLS stream; screen and camera tests run only when a display or `/dev/video0` is present.

## License

[Apache-2.0](LICENSE)
