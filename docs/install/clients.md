# Other MCP clients

The server speaks MCP over stdio, or [over HTTP](http.md). Install it first, then use the command that matches how you installed it.

## Install

=== "uv (recommended)"

    ```sh
    uvx fast-mcp-gears
    ```

    There is nothing to install: `uvx` downloads the server and its dependencies on the first run, then starts it. Run it once yourself: on a slow connection the download can take a minute or two, and a client may give up before it ends. When it stops printing, or prints nothing at all, it is waiting for a client: press Ctrl+C.

    `uvx` keeps using the version it has. Run `uvx fast-mcp-gears@latest` once to get a newer one.

=== "pip"

    ```sh
    pip install fast-mcp-gears
    ```

    Run it inside a virtual environment.

Then connect your client with one of the commands below. With pip, use the full path to the virtual environment's Python, because clients do not activate it: `/path/to/venv/bin/python`, on Windows `C:\path\to\venv\Scripts\python.exe`. In file names, `~` is your home folder, on Windows `%USERPROFILE%`.

### The `live` extra

`start_webrtc_server` and `start_netgear_async` also need the `live` extra: use `uvx --from "fast-mcp-gears[live]" fast-mcp-gears` as the command, or `pip install "fast-mcp-gears[live]"`. The Claude Code plugin includes it.

## Claude Code without the plugin

=== "uv"

    ```sh
    claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- uvx fast-mcp-gears
    ```

=== "pip"

    ```sh
    claude mcp add fast-mcp-gears -e FMM_ROOTS=/path/to/media -- /path/to/venv/bin/python -m fast_mcp_gears
    ```

## Codex

The Codex CLI, its IDE extension and the ChatGPT desktop app share one configuration.

=== "uv"

    ```sh
    codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- uvx fast-mcp-gears
    ```

=== "pip"

    ```sh
    codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- /path/to/venv/bin/python -m fast_mcp_gears
    ```

Then add two lines to its entry in `~/.codex/config.toml`. By default Codex gives a server 10 seconds to start and a tool call 60 seconds to finish, but a call here may wait for its job up to `FMM_MAX_SYNC_SECONDS` (120):

```toml
[mcp_servers.fast-mcp-gears]
# keep the command and args lines that are already here
startup_timeout_sec = 60
tool_timeout_sec = 180
```

## Install as a plugin

Codex, VS Code and Cursor can also install this repository as a plugin. You need [uv](https://docs.astral.sh/uv/) and [FFmpeg](ffmpeg.md). The commands on the rest of this page do the same job and let you write the media folder into the client's settings, so use them if you do not want to set an environment variable.

**1. Set your media folder.** The plugin has no settings of its own; it reads the `FMM_ROOTS` environment variable and does not start without it.

=== "Linux and macOS"

    Add this line to your shell profile, such as `~/.bashrc` or `~/.zshrc`:

    ```sh
    export FMM_ROOTS=/path/to/media
    ```

    Open a new terminal and start the client from it. A client opened from the desktop may not see variables set in a shell profile.

=== "Windows"

    ```powershell
    setx FMM_ROOTS "C:\path\to\media"
    ```

    Leave out a `\` at the end of the folder: `setx` would save a wrong path. Then close the client and open it again; a terminal that is already open does not see the new value either.

**2. Download the server.** Run `uvx fast-mcp-gears` once, as in [Install](#install).

**3. Install the plugin.**

=== "Codex"

    ```sh
    codex plugin marketplace add abhiTronix/fast-mcp-gears
    codex plugin add gears@fast-mcp-gears
    ```

=== "VS Code"

    Open [**Install in VS Code**](https://vscode.dev/redirect?url=vscode%3A%2F%2Fchat-plugin%2Finstall%3Fsource%3DabhiTronix%252Ffast-mcp-gears%26plugin%3Dgears). VS Code asks where to install the plugin; **Copilot** and **VS Code** both work. Then confirm the installation, and trust the plugin if VS Code asks.

    The link needs a local window: it does not work in one connected to WSL, SSH or a container. To install without the link, open the Agent Customizations editor, select **Plugins**, then the **+** next to **User**, and enter `https://github.com/abhiTronix/fast-mcp-gears`.

=== "Cursor"

    Clone the repository into Cursor's folder for local plugins, then restart Cursor:

    ```sh
    git clone --depth 1 https://github.com/abhiTronix/fast-mcp-gears "$HOME/.cursor/plugins/local/gears"
    ```

Other [settings](../configuration.md) work the same way. Codex passes on only `FMM_ROOTS`, `FMM_OUTPUT_DIR`, `FMM_FFMPEG`, `FMM_TOOLSETS`, `FMM_ALLOW_DEVICES` and `FMM_ALLOW_PRIVATE_URLS`. The plugin does not include [the `live` extra](#the-live-extra) in these clients.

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

On Windows, double each backslash in JSON: `C:\\path\\to\\media`.
