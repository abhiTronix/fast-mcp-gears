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

See it work

## A real session, real output.

![An animation of a rocket launch video. Asked when the rocket lifts off, Claude first gets 16 moments of the video in one image, says that liftoff is somewhere around 19 to 23 seconds, looks at a frame every 0.2 seconds there, and answers: about 20 seconds](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/watch.webp>)

From a real Claude session, with the waits and lookup calls left out. Footage: NASA (Artemis I), shortened to 32 seconds. There is also [a recording of a whole session](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/session.gif>), 45 seconds long.

- **Watch a video**

  An 18-second test video, then the storyboard the server makes of it: six scenes in one image, with their times.
- **Fix shaky footage**

  ![A bike ride filmed with a shaky camera. Asked to fix the shake without black edges, Claude runs stabilize\_video; a white bar then slides across the ride, from the shaky picture to the stabilized one, with 70% less shake](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/ride.webp>)

  One sentence to Claude, and 70% less shake, measured on this 7-second clip.

  Bike footage: [Sunset Trail, Southern California](<https://www.youtube.com/watch?v=z-vdANxEQeg>) by Ben Goyette, [Creative Commons Attribution](<https://support.google.com/youtube/answer/2797468>); shortened, stabilized and captioned.
- **Make it streamable**

  A video packaged as HLS in three sizes, then playing in a browser that moves from the small size up to 720p.
- **Watch it live**

  The same source on a live web page over MJPEG, then over WebRTC.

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

  Trim, transcode with GPU encoding where it works, make GIFs, swap audio, add a watermark, put videos side by side.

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

fast-mcp-gears is licensed under [Apache-2.0](<https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE>). It builds on [VidGear](<https://github.com/abhiTronix/vidgear>), [DeFFcode](<https://github.com/abhiTronix/deffcode>), FFmpeg and the [MCP Python SDK](<https://github.com/modelcontextprotocol/python-sdk>): see [what powers the tools](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#what-powers-the-tools>).
