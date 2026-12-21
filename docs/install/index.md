# Install

## Requirements

- Python 3.11 or newer.
- FFmpeg 5.1 or newer on `PATH`, or set `FMM_FFMPEG` to the binary. The server checks FFmpeg at startup and exits if it is missing.
- **Windows:** install FFmpeg with WinGet, Chocolatey or Scoop.
- **WSL:** screen capture needs a Python with `os.memfd_create`. The one from your distribution has it; the one uv downloads may not.

Or run it in [Docker](docker.md), which brings its own Python and FFmpeg.

## Pick a way

| You use | Go to |
|---|---|
| Claude Code | [Claude Code plugin](claude-code.md): no clone, no install step |
| Codex, VS Code, Cursor, Copilot CLI, Claude Desktop, ChatGPT desktop | Install below, then [Other clients](clients.md) |
| Several clients, or jobs that outlive a client | [Over HTTP](http.md) |
| A script or a scheduled task, no Python on the host | [Docker](docker.md) |

## Install from the repository

1. Clone it:

    ```sh
    git clone https://github.com/abhiTronix/fast-mcp-gears.git
    cd fast-mcp-gears
    ```

2. Install it with **one** of these tools:

    === "uv (recommended)"

        ```sh
        uv sync
        ```

        It creates `.venv` and installs the exact versions pinned in `uv.lock`, plus the `dev` group.

    === "pip"

        ```sh
        pip install .
        ```

        Run it inside a virtual environment. It installs the newest versions that `pyproject.toml` allows.

3. [Connect your MCP client](clients.md).

### The `live` extra

`start_webrtc_server` and `start_netgear_async` also need the `live` extra, about 145 MB on disk: `uv sync --extra live` or `pip install ".[live]"`. The Claude Code plugin includes it.
