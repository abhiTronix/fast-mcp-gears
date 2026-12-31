# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0, a minor version may change tools and their parameters.

## [Unreleased]

## [0.3.0] - 2026-12-31

### Added

- The `text` filter takes a time (`start`, `end`), a place (`position`, `margin`) and a `color`. Before, text was white, placed by pixel, and stayed for the whole video.
- A tool, `remove_silence`: it finds the silent parts of a video and cuts them out, picture and sound together. By default it cuts pauses of half a second or more that are quieter than -30 dB; both limits can be changed.
- `speed` in `transcode_video`, from 0.25 to 4. The sound follows and keeps its pitch.
- `compose_videos` joins videos with hard cuts: `layout="cut"`, exact to the frame.
- `top` and `bottom` as positions for text, for the logo of `add_watermark` and for the small picture of `compose_videos`, and `margin` for the small picture.

### Changed

- `compose_videos` with `crossfade` keeps the sound when one of the clips has none; that clip is silent. Before, the whole video lost its sound without a word.
- README and docs home: the clips about streaming and live pages show real footage and are about half as long.

## [0.2.4] - 2026-12-31

### Fixed

- `compose_videos` with `crossfade` no longer loses part of the picture while reporting success. It happened when a clip's sound ran longer than its picture by more than the fade, when the picture started later than the sound, and when `fade_sec` was shorter than one frame. A clip whose picture is shorter than its sound now holds its first or last frame.
- `compose_videos` with `crossfade` keeps the sound in sync when a clip's sound starts later than its picture. Before, that sound was played too early.

## [0.2.3] - 2026-12-30

### Changed

- `storyboard` notices sudden changes that are too weak to count as a new scene, such as a cut between two dark pictures. It uses half of its spare pictures for them, and lists the parts it has no picture of in the new field `skipped`. Before, it left them out without saying so. In a test with a card on screen for 0.4 seconds, Claude found it in 20 of 20 runs instead of 11 of 20.
- The `watch_video` prompt and the `watch-video` skill tell the agent to look at the `skipped` parts.
- README and docs home: two short clips with real footage show an agent finding a moment in a video and steadying a shaky one.

## [0.2.2] - 2026-12-27

### Changed

- README and docs: every command is on one line and works in PowerShell, bash and zsh. Running over HTTP and Docker in the background have their own commands for Windows.
- Docs: what the plugin needs on Windows, the startup errors Windows shows, and how to find a microphone's name.

### Fixed

- Windows: `record_screen`, `capture_screenshot` and `open_source` capture the monitor with the number `list_capture_devices` shows. Before, monitor 1 failed on a PC with one monitor. Windows captures one monitor at a time, so `0` (all) is refused when there are several.
- Windows: a second capture of a monitor that is already being captured is refused with a clear message. Before, it ignored its `region` and ended the first one, so a recording could be cut short.
- Microphone names with characters such as `®`, `'` or `,` are accepted.
- Windows: `list_capture_devices` no longer lists microphones as cameras.
- Recording with a microphone works with FFmpeg 9.1, which refused one of the options.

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

[Unreleased]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.3.0...main
[0.3.0]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.4...v0.3.0
[0.2.4]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/abhiTronix/fast-mcp-gears/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/abhiTronix/fast-mcp-gears/releases/tag/v0.1.0
