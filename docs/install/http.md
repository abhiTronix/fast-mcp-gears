# Over HTTP

Over stdio, the client starts the server and all jobs end with it. Over HTTP you start the server yourself: several clients can share it, and jobs go on while no client is connected.

1. Start the server with a port and a token.

    === "uv"

        === "Linux and macOS"

            ```sh
            export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
            FMM_ROOTS=/path/to/media FMM_HTTP_PORT=8765 uvx fast-mcp-gears
            ```

        === "Windows"

            ```powershell
            $env:FMM_HTTP_TOKEN = [guid]::NewGuid().ToString("N")
            $env:FMM_ROOTS = "C:\path\to\media"
            $env:FMM_HTTP_PORT = "8765"
            uvx fast-mcp-gears
            ```

    === "pip"

        === "Linux and macOS"

            ```sh
            export FMM_HTTP_TOKEN="$(openssl rand -hex 32)"
            FMM_ROOTS=/path/to/media FMM_HTTP_PORT=8765 /path/to/venv/bin/python -m fast_mcp_gears
            ```

        === "Windows"

            ```powershell
            $env:FMM_HTTP_TOKEN = [guid]::NewGuid().ToString("N")
            $env:FMM_ROOTS = "C:\path\to\media"
            $env:FMM_HTTP_PORT = "8765"
            C:\path\to\venv\Scripts\python.exe -m fast_mcp_gears
            ```

2. Connect a client to `http://127.0.0.1:8765/mcp` with that token. For Claude Code, in a terminal where `FMM_HTTP_TOKEN` is set to it:

    === "Linux and macOS"

        ```sh
        claude mcp add --transport http fast-mcp-gears http://127.0.0.1:8765/mcp --header "Authorization: Bearer $FMM_HTTP_TOKEN"
        ```

    === "Windows"

        ```powershell
        claude mcp add --transport http fast-mcp-gears http://127.0.0.1:8765/mcp --header "Authorization: Bearer $env:FMM_HTTP_TOKEN"
        ```

## Results after the connection ends

To read a result later, start the job with `background=true`, keep its `session_id`, and call `get_session` with the same token. A job without `background=true` stops when its call is cancelled or its connection breaks.

## Several users

`FMM_HTTP_TOKEN` takes several tokens, separated by commas. Each one is a separate user who cannot see or close the sessions of the others. Files are shared: every user can read the media folders and all outputs.

!!! warning "No TLS"
    The server has no TLS, so a token sent over a network can be read on the way. Keep the default address `127.0.0.1`, or put an HTTPS reverse proxy or an SSH tunnel in front. With any other `FMM_BIND_HOST`, the server does not start over HTTP without a token.

Pages on `localhost` count as this site whatever their port, so without a token a page from another local web app can reach the server. Set a token when you run untrusted local web apps. More in [Safety](../safety.md).
