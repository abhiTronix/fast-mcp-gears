# Docker

The image holds Python, FFmpeg and the server, for work that should go on without you: a script, a scheduled task or an agent starts a job, and anyone with the token collects it later. It is published for amd64 and arm64:

```sh
docker pull ghcr.io/abhitronix/fast-mcp-gears
```

Without a tag you get the latest release. Add one, such as `:0.2.2`, to stay on a version.

Media is mounted read-only at `/media` and results go to `/output`. On Linux, `--user` makes the files belong to you; Docker Desktop on Windows does not need it. Create the output folder first, or Docker makes it as root.

## In the background, over HTTP

```sh
export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
docker run -d --name fast-mcp-gears --init --restart unless-stopped --user "$(id -u):$(id -g)" -p 127.0.0.1:8765:8765 -v /path/to/media:/media:ro -v /path/to/output:/output -e FMM_HTTP_PORT=8765 -e FMM_HTTP_TOKEN ghcr.io/abhitronix/fast-mcp-gears
```

```powershell
$env:FMM_HTTP_TOKEN = [guid]::NewGuid().ToString("N")
docker run -d --name fast-mcp-gears --init --restart unless-stopped -p 127.0.0.1:8765:8765 -v C:\path\to\media:/media:ro -v C:\path\to\output:/output -e FMM_HTTP_PORT=8765 -e FMM_HTTP_TOKEN ghcr.io/abhitronix/fast-mcp-gears
```

Connect a client to `http://127.0.0.1:8765/mcp` with the token, as in [Over HTTP](<https://abhitronix.github.io/fast-mcp-gears/latest/install/http/index.md>), and start jobs with `background=true`. `docker stop` ends running jobs without leaving partial files, but jobs and results live in memory: after a restart only the finished files are there.

## For one client, over stdio

Use `docker` as the command. The container and its jobs end with the client.

```json
{
  "mcpServers": {
    "fast-mcp-gears": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "--init", "-v", "/path/to/media:/media:ro", "-v", "/path/to/output:/output", "ghcr.io/abhitronix/fast-mcp-gears"]
    }
  }
}
```

The container runs as user 1000; add `--user` as above if yours is another one.

## What differs from a local install

- **Settings:** pass any variable from [Configuration](<https://abhitronix.github.io/fast-mcp-gears/latest/configuration/index.md>) with `-e`. The image sets `FMM_MAX_JOBS=2`, because the server cannot see a limit set with `--cpus`; raise it to suit.
- **Devices:** there is no camera, screen or microphone in the container, and their tools are off. Network sources work; cameras in your own network need `FMM_ALLOW_PRIVATE_URLS=1`.
- **Not included:** GPU encoding, and the `live` extra for WebRTC and `NetGear_Async`.
