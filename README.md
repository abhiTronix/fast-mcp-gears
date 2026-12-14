# fast-mcp-gears

A high-performance Model Context Protocol (MCP) server for real-time video and audio processing, powered by the [VidGear](https://github.com/abhiTronix/vidgear) Python framework and [DeFFcode](https://github.com/abhiTronix/deffcode).

> **Status: early development.** The foundation (configuration, safety layer, stdio server) and the `inspect` tools are in place. Frame, edit and live tools are coming next.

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

## Use with an MCP client

The server speaks MCP over stdio. For Claude Code:

```sh
claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
  uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
```

For other clients, run `uv run --directory /path/to/fast-mcp-gears fast-mcp-gears` (or, in an activated environment, `fast-mcp-gears`) as a stdio server.

## Tools

| Tool | What it does |
|---|---|
| `system_info` | Versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and build flags, hardware accelerators, optional backends, display availability, enabled toolsets, readable roots, output directory and limits. Call it first. |
| `list_ffmpeg_capabilities` | What this FFmpeg build supports: `encoders`, `decoders`, `demuxers`, `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`, with an optional substring filter. |

Both are read-only.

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
- **URLs:** only `http(s)`, `rtsp(s)`, `rtmp(s)` and `srt` sources. Hosts that resolve to private, loopback, link-local or cloud-metadata addresses are refused unless `FMM_ALLOW_PRIVATE_URLS=1`. Pseudo-protocols such as `file:`, `concat:` and `data:` are blocked.
- **Filters:** tools take a typed list of filter operations (scale, crop, rotate, text, …), validated and escaped by one compiler. No raw FFmpeg strings unless `FMM_ALLOW_RAW_FFMPEG=1`.
- **Secrets:** every `FMM_SECRET_*` value and any `user:pass@` in a URL is replaced with `***` in all tool results and errors, including FFmpeg output.

## Development

```sh
uv run pytest
```

With pip instead: `pip install -e . --group dev && pytest` (pip 25.1+).

Tests generate every media clip with FFmpeg's `lavfi` at session start; no binary fixtures are stored in git.

## License

[Apache-2.0](LICENSE)
