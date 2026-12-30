# Configuration

All settings come from environment variables. The server reads them once at startup.

| Variable | Default | Meaning |
| --- | --- | --- |
| `FMM_ROOTS` | current directory | Directories inputs may be read from, separated by `os.pathsep` (`:` on Linux and macOS, `;` on Windows). Use absolute paths: a relative one starts from the folder the client runs the server in. |
| `FMM_REQUIRE_ROOTS` | `0` | Stop at startup when `FMM_ROOTS` is not set, instead of using the current directory. The [plugin for Codex, VS Code and Cursor](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>) sets it. |
| `FMM_OUTPUT_DIR` | `<first root>/fmm-output` | The directory the server writes files to |
| `FMM_HTTP_PORT` | – | Serve [over HTTP](<https://abhitronix.github.io/fast-mcp-gears/latest/install/http/index.md>) on this port instead of stdio |
| `FMM_HTTP_TOKEN` | – | Bearer tokens for HTTP, at least 16 characters each, separated by commas. Required when `FMM_HTTP_PORT` is set and `FMM_BIND_HOST` is not a loopback address. |
| `FMM_FFMPEG` | `ffmpeg` on `PATH` | [FFmpeg](<https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/index.md>) binary, or its folder |
| `FMM_TOOLSETS` | `inspect,frames,edit` | Enabled [tool groups](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/index.md>): `inspect`, `frames`, `edit`, `live`, `serve`, `network`, `expert` |
| `FMM_ALLOW_PRIVATE_URLS` | `0` | Allow URL sources and broadcast destinations on private, loopback or link-local addresses (cameras in your own network need `1`) |
| `FMM_ALLOW_DEVICES` | `0` | Allow cameras, screen capture and microphones |
| `FMM_ALLOW_RAW_FFMPEG` | `0` | Allow the `expert` group, which also has to be in `FMM_TOOLSETS` |
| `FMM_BIND_HOST` | `127.0.0.1` | Address that the HTTP transport, the preview and streaming servers and the NetGear receivers listen on |
| `FMM_MAX_SYNC_SECONDS` | `120` | How long a tool call waits for its job before it returns a `session_id` |
| `FMM_MAX_JOBS` | half the CPUs | Jobs running at the same time; more are queued |
| `FMM_MAX_SESSIONS` | `8` | Live sessions and queued and running jobs together; more are refused |
| `FMM_SESSION_TTL` | `600` | Seconds a finished job's result is kept after the last look, and an unused live session stays open |
| `FMM_MAX_LIVE_SECONDS` | `7200` | Longest life of a live session; raise it for longer broadcasts or recordings |
| `FMM_SECRET_<NAME>` | – | Stream keys and passwords, at least 8 characters. Tools take a reference (`<NAME>`), never the raw secret. |

The server stops at startup with a message when a setting is wrong: a folder in `FMM_ROOTS` that does not exist, an unknown group in `FMM_TOOLSETS`, a token or secret that is too short, or no working FFmpeg.
