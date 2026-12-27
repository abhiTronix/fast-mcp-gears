# Safety

The server gives a model access to files, URLs and, if you allow it, devices. These are the limits it keeps.

## Paths

Inputs, and every file an image pattern matches, must resolve (symlinks followed) inside `FMM_ROOTS`. Outputs go only under `FMM_OUTPUT_DIR` and never replace a file unless the tool is asked to. The `network` group also keeps its keys and sockets in `~/.fast-mcp-gears`, readable by your user only; secret keys are never returned.

## URLs

Only `http(s)`, `rtsp(s)`, `rtmp(s)` and `srt` sources. Hosts that resolve to private, loopback, link-local or cloud-metadata addresses are refused unless `FMM_ALLOW_PRIVATE_URLS=1`. Pseudo-protocols such as `file:`, `concat:` and `data:` are blocked, and FFmpeg gets a per-scheme protocol whitelist, so a remote playlist cannot read local files.

> [!NOTE]
>
> **Known limit**
>
> The check runs before FFmpeg opens the URL, so a host that changes its address afterwards (DNS rebinding) or an HTTP redirect can still lead FFmpeg to a private address.

## Local playlists

HLS, DASH, IMF and concat files under the roots are refused as sources, whatever their name, because their entries could point outside the roots.

## Broadcasts

`start_restream` sends the picture to the address it is given, stream key included. Let your client ask before it runs: the tool is marked destructive and open-world.

## HTTP transport

It needs a token on any address that other machines can reach, and refuses requests from web pages of other sites. Pages on `localhost` count as this site whatever their port, so without a token a page from another local web app can reach the server; set a token when you run untrusted local web apps. Session handles belong to the token that made them.

## NetGear

A sender sends the picture to the address it is given and is marked destructive and open-world, like a broadcast. Use `secure`, and `allowed_ips` on the receiver, on networks you do not trust.

## Raw FFmpeg

The `expert` tools check inputs and outputs like all others and refuse options, formats and filters known to open files or addresses. These checks stop mistakes; they are not a sandbox, because FFmpeg has too many ways to open a file. Turn the group on only for a model and sources you trust.

## Web servers

They listen on `127.0.0.1` unless `FMM_BIND_HOST` says otherwise. With another address, anyone who can reach it can open a preview page; there is no password. Served folders have an unguessable address, and requests from foreign host names or other sites' pages are refused. WebRTC pictures go over UDP on all network interfaces, but only to viewers who could open the page. Everyone who opens it can read its TURN password.

## Devices

Cameras, screens and microphones work only with `FMM_ALLOW_DEVICES=1`.

## Filters

Tools take a typed list of [filter operations](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#filters>) (scale, crop, rotate, text, …), validated and escaped by one compiler. Only the `expert` group takes raw FFmpeg options.

## Secrets

Every `FMM_SECRET_*` value, every `FMM_HTTP_TOKEN` and any `user:pass@` in a URL is replaced with `***` in all tool results and errors, including FFmpeg output, and in the server's log.

See [Privacy](<https://abhitronix.github.io/fast-mcp-gears/latest/privacy/index.md>) for what the server reads, keeps and sends.
