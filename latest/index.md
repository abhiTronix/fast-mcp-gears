![](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/icon.png>)

43 tools · 4 prompts · Apache-2.0

# Video tools for AI agents.

Let Claude Code, Codex, Cursor and other agents watch, edit, package and stream video through MCP. **Fast, local, no cloud.**

Install the plugin

```text
/plugin marketplace add abhiTronix/fast-mcp-gears
/plugin install gears@fast-mcp-gears
```

It asks for your media folder: [all steps](<https://abhitronix.github.io/fast-mcp-gears/latest/install/claude-code/index.md>)

```sh
codex plugin marketplace add abhiTronix/fast-mcp-gears
codex plugin add gears@fast-mcp-gears
```

First set `FMM_ROOTS` to your media folder: [all steps](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>)

[Install in VS Code](<https://vscode.dev/redirect?url=vscode%3A%2F%2Fchat-plugin%2Finstall%3Fsource%3DabhiTronix%252Ffast-mcp-gears%26plugin%3Dgears>)

First set `FMM_ROOTS` to your media folder: [all steps](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>)

```sh
git clone --depth 1 https://github.com/abhiTronix/fast-mcp-gears "$HOME/.cursor/plugins/local/gears"
```

First set `FMM_ROOTS` to your media folder: [all steps](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>)

[Browse the tools](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/index.md>)

Also works with any MCP client

Copilot CLI · Claude Desktop · ChatGPT desktop · and more

[![Find Fast MCP Gears on Product Hunt](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/producthunt.svg>)](<https://www.producthunt.com/products/fast-mcp-gears?embed=true&utm_source=badge-featured&utm_medium=badge&utm_campaign=badge-fast-mcp-gears>)

See it work

## A real session, real output.

![A recording of Claude Code beside two videos. Asked to fix the shaky bike ride ride.mp4 without black edges, Claude calls system\_info, probe\_media, stabilize\_video and extract\_frames; ride\_stabilized.mp4, the file it made, then plays below the original, with about 70% less shake](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/session.webp>)

Claude Code on the left; on the right, the clip and the video Claude made. The session is sped up.[^/fast-mcp-gears/latest/#bike]

- **Watch a video**

  Asked when the rocket lifts off, Claude looks at 16 moments in one image, then closer, and answers.[^/fast-mcp-gears/latest/#rocket]
- **Fix shaky footage**

  One sentence to Claude, and 70% less shake, measured on this 7-second clip.[^/fast-mcp-gears/latest/#bike]
- **Make it streamable**

  One HLS stream in three sizes. On a slow connection the browser starts at 360p, then moves up to 720p.[^/fast-mcp-gears/latest/#spring]
- **Watch it live**

  A recording from the space station played as a live source, on a web page over MJPEG, then over WebRTC.[^/fast-mcp-gears/latest/#earth]

01 · Prompts

## One prompt per job. The tools chain themselves.

A prompt is a short recipe: the agent probes the source first, then calls the tools in order. Clients show prompts as commands or in a menu; each one is offered when the groups it needs are on. The plugin also brings a [skill](<https://abhitronix.github.io/fast-mcp-gears/latest/prompts/index.md#skill>), so the agent can watch a video this way without you picking a prompt.

| Prompt | Arguments | Needs the groups | What it does |
| --- | --- | --- | --- |
| `watch_video` | `source` | `frames`, `inspect` | Watch a video and summarise it. |
| `fix_shaky_footage` | `source` | `edit`, `frames`, `inspect` | Stabilize a shaky video, choosing the best method on a short sample. |
| `make_streamable` | `source`, `platform` | `edit`, `inspect` | Package a video for adaptive streaming (DASH or HLS). |
| `go_live` | `source`, `destination` | `inspect`, `live` | Check a live source and broadcast it to a streaming server. |

02 · The tools

## 43 tools in seven groups.

Three groups are on by default; live sources, web servers, NetGear and raw FFmpeg are off until you turn them on.

- frames

  **Watch and summarise**

  A storyboard puts a whole video in one image of its scenes, the cheapest way for a model to see it.

  `storyboard` · `grab_frame` · `analyze_video`
- edit

  **Cut, convert and fix**

  Trim, join, speed up, cut out silence, add text or a watermark, make GIFs, swap audio, put videos side by side, transcode with GPU encoding where it works.

  `trim_video` · `transcode_video` · `compose_videos`
- edit

  **Remove camera shake**

  With VidGear's stabilizers or FFmpeg's vid.stab, keeping the sound in sync.

  `stabilize_video`
- edit · serve

  **Make it streamable**

  Package a video as DASH or HLS in several resolutions, and serve it to a player.

  `package_adaptive_stream` · `serve_directory`
- live

  **Record or broadcast**

  A camera, a screen or a stream, to a file or to an RTMP, RTSP or SRT server.

  `start_recording` · `record_screen` · `start_restream`
- serve · network

  **Watch live, anywhere**

  A live picture in a browser over MJPEG or WebRTC, or on another machine with NetGear.

  `start_preview_server` · `start_webrtc_server` · `start_netgear_sender`

03 · Why it works

## Agents take the shortest path. The server keeps it safe.

Every call is checked before FFmpeg runs, and results come back as files and images the agent can look at.

- Safe by default

  **Only the folders you name**

  Inputs stay inside `FMM_ROOTS`, private addresses are refused, outputs never replace a file unless asked. Devices and raw FFmpeg are off until you allow them. [Safety](<https://abhitronix.github.io/fast-mcp-gears/latest/safety/index.md>)
- Typed, not raw

  **No command lines to get wrong**

  Scale, crop, rotate, text and the other filters are a typed list, validated and escaped by one compiler. Only the `expert` group takes raw FFmpeg options.
- Long jobs

  **Edits that outlive a call**

  A long edit reports progress, then hands back a session to check on later. A failed or cancelled job leaves no partial file. [How tools work](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md>)
- Made to be seen

  **Results the model can check**

  Frames and storyboards come back as images, so the agent can look at what it made before it says it is done.

## Give your agent eyes for video.

Fast MCP Gears is licensed under [Apache-2.0](<https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE>). It builds on [VidGear](<https://github.com/abhiTronix/vidgear>), [DeFFcode](<https://github.com/abhiTronix/deffcode>), FFmpeg and the [MCP Python SDK](<https://github.com/modelcontextprotocol/python-sdk>): see [what powers the tools](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#what-powers-the-tools>).

[^/fast-mcp-gears/latest/#rocket]: Rocket footage: NASA (Artemis I), shortened to 32 seconds.

[^/fast-mcp-gears/latest/#bike]: Bike footage, edited: [Sunset Trail, Southern California](<https://www.youtube.com/watch?v=z-vdANxEQeg>) by Ben Goyette, [Creative Commons Attribution](<https://support.google.com/youtube/answer/2797468>).

[^/fast-mcp-gears/latest/#spring]: Film, cropped and shortened: [Spring](<https://studio.blender.org/films/spring/>), © Blender Foundation | cloud.blender.org/spring, [CC BY 4.0](<https://creativecommons.org/licenses/by/4.0/>). The slow connection is simulated.

[^/fast-mcp-gears/latest/#earth]: Earth footage, cropped and shortened: [NASA](<https://svs.gsfc.nasa.gov/30623>).
