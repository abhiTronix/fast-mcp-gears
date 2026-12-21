# Other MCP clients

The server speaks MCP over stdio, or [over HTTP](http.md). Install it first, then use the command that matches how you installed it.

## Install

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

3. Connect your client with one of the commands below.

### The `live` extra

`start_webrtc_server` and `start_netgear_async` also need the `live` extra, about 145 MB on disk: `uv sync --extra live` or `pip install ".[live]"`. The Claude Code plugin includes it.

## Claude Code without the plugin

=== "uv"

    ```sh
    claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
      uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
    ```

=== "pip"

    ```sh
    claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
      /path/to/venv/bin/python -m fast_mcp_gears
    ```

## Codex

The Codex CLI, its IDE extension and the ChatGPT desktop app share one configuration.

=== "uv"

    ```sh
    codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- \
      uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
    ```

=== "pip"

    ```sh
    codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- \
      /path/to/venv/bin/python -m fast_mcp_gears
    ```

Then add two lines to its entry in `~/.codex/config.toml`. By default Codex gives a server 10 seconds to start and a tool call 60 seconds to finish, but a call here may wait for its job up to `FMM_MAX_SYNC_SECONDS` (120):

```toml
[mcp_servers.fast-mcp-gears]
# keep the command and args lines that are already here
startup_timeout_sec = 60
tool_timeout_sec = 180
```

## Clients configured with JSON

Put the server into the client's file:

| Client | File |
|---|---|
| VS Code (Copilot) and Copilot CLI | `~/.copilot/mcp-config.json`, or `.mcp.json` in the workspace folder |
| Cursor | `~/.cursor/mcp.json`, or `.cursor/mcp.json` in the project |
| Claude Desktop | `claude_desktop_config.json`, opened from **Settings → Developer → Edit Config** |

=== "uv"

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

=== "pip"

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
