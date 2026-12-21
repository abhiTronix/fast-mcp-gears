# Get started

![Fast MCP Gears: video tools for AI agents](../assets/banner.webp)

You need **FFmpeg 5.1 or newer** on `PATH` (or set `FMM_FFMPEG` to the binary), and either [uv](https://docs.astral.sh/uv/) or Python 3.11 or newer. On Windows, install FFmpeg with WinGet, Chocolatey or Scoop. [Docker](docker.md) brings its own Python and FFmpeg.

## Set up your client

=== "Claude Code"

    The repository is a Claude Code plugin; you do not clone or install anything. In a Claude Code session:

    ```text
    /plugin marketplace add abhiTronix/fast-mcp-gears
    /plugin install gears@fast-mcp-gears
    ```

    The first start installs the dependencies and takes a few minutes; `/mcp` may show the server as failed until it ends. [Full guide](claude-code.md)

=== "Other clients"

    For Codex, VS Code, Cursor, Copilot CLI, Claude Desktop or the ChatGPT desktop app, clone the repository and install it:

    ```sh
    git clone https://github.com/abhiTronix/fast-mcp-gears.git
    cd fast-mcp-gears
    uv sync
    ```

    Then add it to your client, for example Codex:

    ```sh
    codex mcp add fast-mcp-gears --env FMM_ROOTS=/path/to/media -- \
      uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
    ```

    [Full guide](clients.md), with pip and the JSON for each client.

=== "Over HTTP"

    Start the server yourself, so several clients can share it and jobs go on without one:

    ```sh
    export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
    FMM_ROOTS=/path/to/media FMM_HTTP_PORT=8765 \
      uv run --directory /path/to/fast-mcp-gears fast-mcp-gears
    ```

    Connect a client to `http://127.0.0.1:8765/mcp` with that token. [Full guide](http.md)

=== "Docker"

    Build the image from a clone of the repository, then run it over HTTP or as a client's command:

    ```sh
    docker build -t fast-mcp-gears .
    ```

    [Full guide](docker.md)

## Your first five minutes

1. **Check the setup.** Ask *"Run system_info and tell me what works."* `system_info` reports FFmpeg, the groups that are on and the encoders that work.
2. **Watch a video.** Ask *"Look at holiday.mp4 and tell me what happens in it."* The agent looks at a storyboard of its scenes.
3. **Edit it.** Ask *"Trim the first 10 seconds and make a GIF of the rest."* Results go to `FMM_OUTPUT_DIR`.
4. **Turn on more.** Live sources, web servers and NetGear are off by default: see [the groups](../tools/index.md) and [Configuration](../configuration.md).

## Next

<div class="grid cards" markdown>

-   [**Tools**](../tools/index.md)

    ---

    Every tool by group, and what it needs.

-   [**Configuration**](../configuration.md)

    ---

    The `FMM_*` environment variables.

-   [**Safety**](../safety.md)

    ---

    What the server allows and refuses, and why.

-   [**Troubleshooting**](../troubleshooting.md)

    ---

    Windows, WSL, FFmpeg builds and common errors.

</div>
