# Claude Code plugin

The repository is also a Claude Code plugin and its own marketplace. It needs [uv](https://docs.astral.sh/uv/) and [FFmpeg](ffmpeg.md); you do not clone or install anything yourself.

!!! note "Only for Claude Code"
    Codex, Cursor and VS Code can install this plugin too, but they do not fill in its [options](#plugin-options), so its server stops at startup. Add the server [as a command](clients.md) there.

## Install the plugin

=== "In a Claude Code session"

    ```text
    /plugin marketplace add abhiTronix/fast-mcp-gears
    /plugin install gears@fast-mcp-gears
    ```

=== "From your shell"

    ```sh
    claude plugin install gears --marketplace abhiTronix/fast-mcp-gears \
      --config media_roots=/path/to/media
    ```

## Plugin options

The plugin asks for these settings. Each one sets the variable described in [Configuration](../configuration.md). Change them later with `/plugin configure gears@fast-mcp-gears`.

| Option | Default | Sets |
|---|---|---|
| `media_roots` | (required) | `FMM_ROOTS` |
| `toolsets` | `inspect,frames,edit` | `FMM_TOOLSETS` |
| `allow_devices` | `false` | `FMM_ALLOW_DEVICES` |
| `allow_private_urls` | `false` | `FMM_ALLOW_PRIVATE_URLS` |

## First start

The first session installs the server's locked dependencies (about 455 MB of downloads and cache), which can take several minutes. Claude Code holds your first prompt until the install ends; press ++esc++ to take the prompt back.

!!! warning "The server shows as failed the first time"
    Claude Code's 30-second MCP startup limit usually passes before the install ends, so `/mcp` shows the `gears` server as failed. When the plugin reports that its dependencies are installed, run:

    ```text
    /mcp reconnect plugin:gears:gears
    ```

Later sessions connect on their own.

The Claude Desktop app does not load plugins in WSL sessions; use [`claude mcp add`](clients.md#claude-code-without-the-plugin) there.
