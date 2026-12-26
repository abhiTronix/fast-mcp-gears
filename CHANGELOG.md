# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0, a minor version may change tools and their parameters.

## [Unreleased]

## [0.2.1] - 2026-12-26

### Added

- A skill, `watch-video`: an agent that supports skills follows its steps when you ask about a video, without picking a prompt. It comes with the plugin; `npx skills add abhiTronix/fast-mcp-gears` adds it to other agents.

### Changed

- The `watch_video` prompt looks at every second of a video of up to a minute, and the description of `storyboard` says that it can miss a scene of a second or two.

## [0.2.0] - 2026-12-26

### Added

- Docs: a page on installing FFmpeg on Linux, macOS and Windows, and on using a specific build.
- Docs: the site keeps the pages of every release, next to `latest` and `dev`.
- Codex, VS Code and Cursor can install the repository as a plugin. It reads the media folder from `FMM_ROOTS` and does not start without it.
- README and docs: a link that installs the plugin in VS Code.
- `FMM_REQUIRE_ROOTS` stops the server at startup when `FMM_ROOTS` is not set.
- The server is listed in the [MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.abhiTronix/fast-mcp-gears`.

### Changed

- Docs: the Docker pages use the published image, `ghcr.io/abhitronix/fast-mcp-gears`, instead of building it.
- README: a quick start for each kind of client.
- README, the docs home page and "Get started": how to install the plugin in Codex, VS Code and Cursor.

## [0.1.0] - 2026-12-26

The first release.

### Added

- **Look at video:** probe files and streams, grab frames, and see a whole video as one labelled storyboard. Analysis finds scene cuts, black or frozen parts, uneven frame rates and keyframe spacing.
- **Edit:** trim, transcode (with GPU encoders where they work), stabilize in three modes, compose, watermark, make GIFs, swap audio, and package as HLS or DASH. Long jobs run in the background and report progress.
- **Live** (off by default): open cameras, screens and streams, read frames from them, record, check stream health and restream.
- **Serve** (off by default): share a folder over HTTP, and preview a source in the browser over MJPEG or WebRTC.
- **Network** (off by default): send pictures between machines with NetGear, encrypted if you want.
- **Expert** (off by default, needs a second switch): FFmpeg with your own options.
- Prompts that chain the tools for common jobs.
- Limits on what an agent can reach: folders, private addresses, devices, and secrets that are never shown.
- Ways to run it: a Claude Code plugin, any MCP client over stdio, HTTP with tokens, and a Docker image.
- Python 3.11 to 3.14 on Linux, macOS and Windows.

[Unreleased]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.1...main
[0.2.1]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/abhiTronix/fast-mcp-gears/releases/tag/v0.1.0
