# Get started

![Fast MCP Gears: video tools for AI agents](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/banner.webp>)

You need [**FFmpeg 5.1 or newer**](<https://abhitronix.github.io/fast-mcp-gears/latest/install/ffmpeg/index.md>) and either [uv](<https://docs.astral.sh/uv/>) or Python 3.11 or newer. [Docker](<https://abhitronix.github.io/fast-mcp-gears/latest/install/docker/index.md>) brings its own Python and FFmpeg.

On Windows, run the commands in PowerShell, not in Command Prompt.

## Set up your client

The repository is a Claude Code plugin; you do not clone or install anything. In a Claude Code session:

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

The first start installs the dependencies and takes a few minutes; `/mcp` may show the server as failed until it ends. [Full guide](<https://abhitronix.github.io/fast-mcp-gears/latest/install/claude-code/index.md>)

Set the environment variable `FMM_ROOTS` to your media folder and run `uvx fast-mcp-gears` once to download the server. Then install the plugin, for example in Codex:

```sh
codex plugin marketplace add abhiTronix/fast-mcp-gears
codex plugin add gears@fast-mcp-gears
```

[Full guide](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>), with the link for VS Code and the command for Cursor.

For Copilot CLI, Claude Desktop or the ChatGPT desktop app, or to use Codex, VS Code or Cursor without the plugin, add the server as a command. uv downloads it on the first start. For example Codex:

```sh
codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- uvx fast-mcp-gears
```

[Full guide](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md>), with pip and the JSON for each client.

Start the server yourself, so several clients can share it and jobs go on without one:

```sh
export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
FMM_ROOTS=/path/to/media FMM_HTTP_PORT=8765 uvx fast-mcp-gears
```

```powershell
$env:FMM_HTTP_TOKEN = [guid]::NewGuid().ToString("N")
$env:FMM_ROOTS = "C:\path\to\media"
$env:FMM_HTTP_PORT = "8765"
uvx fast-mcp-gears
```

Connect a client to `http://127.0.0.1:8765/mcp` with that token. [Full guide](<https://abhitronix.github.io/fast-mcp-gears/latest/install/http/index.md>)

Pull the image, then run it over HTTP or as a client's command:

```sh
docker pull ghcr.io/abhitronix/fast-mcp-gears
```

[Full guide](<https://abhitronix.github.io/fast-mcp-gears/latest/install/docker/index.md>)

## Your first five minutes

1. **Check the setup.** Ask *"Run system\_info and tell me what works."* `system_info` reports FFmpeg, the groups that are on and the encoders that work.
2. **Watch a video.** Ask *"Look at holiday.mp4 and tell me what happens in it."* The agent looks at a storyboard of its scenes.
3. **Edit it.** Ask *"Trim the first 10 seconds and make a GIF of the rest."* Results go to `FMM_OUTPUT_DIR`.
4. **Turn on more.** Live sources, web servers and NetGear are off by default: see [the groups](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/index.md>) and [Configuration](<https://abhitronix.github.io/fast-mcp-gears/latest/configuration/index.md>).

## Next

- [**Tools**](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/index.md>)

  ---

  Every tool by group, and what it needs.
- [**Configuration**](<https://abhitronix.github.io/fast-mcp-gears/latest/configuration/index.md>)

  ---

  The `FMM_*` environment variables.
- [**Safety**](<https://abhitronix.github.io/fast-mcp-gears/latest/safety/index.md>)

  ---

  What the server allows and refuses, and why.
- [**Troubleshooting**](<https://abhitronix.github.io/fast-mcp-gears/latest/troubleshooting/index.md>)

  ---

  Windows, WSL, FFmpeg builds and common errors.
