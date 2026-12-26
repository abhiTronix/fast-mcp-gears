# Other MCP clients

The server speaks MCP over stdio, or [over HTTP](http.md). Install it first, then use the command that matches how you installed it.

## Install

=== "uv (recommended)"

    ```sh
    uvx fast-mcp-gears
    ```

    There is nothing to install: `uvx` downloads the server on its first run, about 325 MB, and starts it. Run it once yourself, because a client may give up before the download ends. When it stops printing, it is waiting for a client: press Ctrl+C.

    `uvx` keeps using the version it has. Run `uvx fast-mcp-gears@latest` once to get a newer one.

=== "pip"

    ```sh
    pip install fast-mcp-gears
    ```

    Run it inside a virtual environment.

Then connect your client with one of the commands below.

### The `live` extra

`start_webrtc_server` and `start_netgear_async` also need the `live` extra, about 145 MB on disk: use `uvx --from "fast-mcp-gears[live]" fast-mcp-gears` as the command, or `pip install "fast-mcp-gears[live]"`. The Claude Code plugin includes it.

## Claude Code without the plugin

=== "uv"

    ```sh
    claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- \
      uvx fast-mcp-gears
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
      uvx fast-mcp-gears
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
          "command": "uvx",
          "args": ["fast-mcp-gears"],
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
