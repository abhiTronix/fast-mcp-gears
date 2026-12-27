# Claude Code plugin

The repository is also a Claude Code plugin and its own marketplace. It needs [uv](<https://docs.astral.sh/uv/>) and [FFmpeg](<https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/index.md>); you do not clone or install anything yourself. On Windows it also needs [Git for Windows](<https://git-scm.com/downloads/win>), whose Git Bash runs the first install.

> [!NOTE]
>
> **Codex, VS Code and Cursor**
>
> They can install the plugin too, but have no [options](<#plugin-options>) to fill in: they read the media folder from the environment. See [Install as a plugin](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>).

## Install the plugin

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

```sh
claude plugin install gears --marketplace abhiTronix/fast-mcp-gears --config media_roots=/path/to/media
```

## Plugin options

The plugin asks for these settings. Each one sets the variable described in [Configuration](<https://abhitronix.github.io/fast-mcp-gears/latest/configuration/index.md>). Change them later with `/plugin configure gears@fast-mcp-gears`.

| Option | Default | Sets |
| --- | --- | --- |
| `media_roots` | (required) | `FMM_ROOTS` |
| `toolsets` | `inspect,frames,edit` | `FMM_TOOLSETS` |
| `allow_devices` | `false` | `FMM_ALLOW_DEVICES` |
| `allow_private_urls` | `false` | `FMM_ALLOW_PRIVATE_URLS` |

## First start

The first session installs the server's locked dependencies, which can take several minutes. Claude Code holds your first prompt until the install ends; press <kbd class="key-escape">Esc</kbd> to take the prompt back.

> [!WARNING]
>
> **The server shows as failed the first time**
>
> Claude Code's 30-second MCP startup limit usually passes before the install ends, so `/mcp` shows the `gears` server as failed. When the plugin reports that its dependencies are installed, run:
>
> ```text
> /mcp reconnect plugin:gears:gears
> ```

Later sessions connect on their own.

The Claude Desktop app does not load plugins in WSL sessions; use [`claude mcp add`](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#claude-code-without-the-plugin>) there.
