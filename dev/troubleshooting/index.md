# Troubleshooting

## The server does not start

The server checks its settings and FFmpeg at startup and exits with a message.

| Message | Fix |
| --- | --- |
| `No working FFmpeg found` | [Install FFmpeg](<https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/index.md>) 5.1 or newer, or set `FMM_FFMPEG` to the binary |
| `No such file or directory`, on Windows `[WinError 2]` or `[WinError 3]` | A folder in `FMM_ROOTS` does not exist |
| `[WinError 123]` | On Windows, separate the folders in `FMM_ROOTS` with `;`, not `:` |
| `[WinError 5]` | `FMM_ROOTS` is not set and the server started in a protected folder, such as `System32`: set `FMM_ROOTS` |
| `Set the environment variable FMM_ROOTS` | The plugin found no media folder: [set `FMM_ROOTS`](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>) and restart the client. VS Code and Cursor show this message in the server's log, Codex only `connection closed`. |
| `FMM_TOOLSETS has unknown groups` | Use the group names the message lists |
| `FMM_HTTP_TOKEN needs at least 16 characters` | Use random text of 16 characters or more, such as from `openssl rand -hex 32`; [on Windows](<https://abhitronix.github.io/fast-mcp-gears/latest/install/http/index.md>) PowerShell can make it |
| `FMM_HTTP_TOKEN is required` | `FMM_HTTP_PORT` is set and `FMM_BIND_HOST` is not a loopback address: set a token |

## Common tool errors

| Error or result | Cause | Fix |
| --- | --- | --- |
| `outside the allowed roots` | The file is not under `FMM_ROOTS` | Move the file or add its folder to `FMM_ROOTS` |
| `status: running` instead of a file | The job took longer than `FMM_MAX_SYNC_SECONDS` and goes on | Call `get_session` with its `session_id` |
| `sessions are already active` | `FMM_MAX_SESSIONS` jobs and sessions are queued or running | Wait, or end one with `close_session` |
| `This tool needs aiortc` or `msgspec` | The `live` extra is missing | [Install it](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#the-live-extra>) |
| `There are no keys yet` | No NetGear keys in `~/.fast-mcp-gears` | Call `generate_netgear_keys`, or copy the folder from the other machine |
| `Cannot list cameras: ...` | `/dev/video*` exists, but v4l-utils or the permission is missing | Do what the message says: `sudo apt install v4l-utils`, or join the `video` group |

## Claude Code

- **`/mcp` shows the plugin as failed on first start.** The install takes longer than Claude Code's 30-second limit. Wait for the "dependencies installed" message, then run `/mcp reconnect plugin:gears:gears`.
- **Claude Desktop in WSL.** It does not load plugins in WSL sessions; [add the server with `claude mcp add`](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#claude-code-without-the-plugin>).

## FFmpeg builds

Some features need FFmpeg built with a library. `list_ffmpeg_capabilities` shows what yours has, and [Install FFmpeg](<https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/index.md>) how to get another.

- **`stabilize_video` with `mode="vidstab"`** needs libvidstab (filters `vidstabdetect` and `vidstabtransform`). Without it the tool says so; `asw` and `kalman` still work.
- **The `text` filter op** needs libfreetype (filter `drawtext`).
- **Hardware encoding** (`nvenc`, `vaapi`, `qsv`) needs a build, a GPU and a driver that support it. `system_info` reports each encoder as `ok` or with the reason it fails.

## Windows

- The NetGear `ssh_tunnel` option is not available.
- To record a microphone, give its name as `ffmpeg -list_devices true -f dshow -i dummy` prints it, without the quotes.
- Screen capture takes one monitor at a time. A second capture of a monitor that is already being captured is refused: use the first one's `session_id`, or end it with `close_session`.
- In JSON client files, double each backslash in paths: `C:\\path\\to\\venv\\Scripts\\python.exe`.

## WSL

- Screen capture needs a Python with `os.memfd_create`. The Python from your distribution has it; the one uv downloads may not.
- Files on Windows drives (`/mnt/c`, …) are slow to read from WSL. Keep media on the Linux disk when you can.

## Browsers

- A page that is neither on this machine nor on HTTPS cannot fetch from `localhost`; that is a browser rule. Open the preview and stream pages from this machine, or put them behind HTTPS.
- Current Chrome and Safari play an HLS manifest URL directly. For DASH, use VLC, FFmpeg or a page with a DASH player.
