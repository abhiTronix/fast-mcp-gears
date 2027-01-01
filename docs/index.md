---
hide:
  - navigation
  - toc
---

<div class="fmg-hero" markdown>

<img class="fmg-hero-icon" src="assets/icon.png" alt="" width="96" height="96">

<span class="fmg-pill">43 tools · 4 prompts · Apache-2.0</span>

# Video tools for AI agents.

<p class="fmg-lead">Let Claude Code, Codex, Cursor and other agents watch, edit, package and stream video through MCP. <strong class="fmg-glow">Fast, local, no cloud.</strong></p>

<p class="fmg-eyebrow">Install the plugin</p>

=== "Claude Code"

    ```text
    /plugin marketplace add abhiTronix/fast-mcp-gears
    /plugin install gears@fast-mcp-gears
    ```

    <small>It asks for your media folder: [all steps](install/claude-code.md)</small>

=== "Codex"

    ```sh
    codex plugin marketplace add abhiTronix/fast-mcp-gears
    codex plugin add gears@fast-mcp-gears
    ```

    <small>First set `FMM_ROOTS` to your media folder: [all steps](install/clients.md#install-as-a-plugin)</small>

=== "VS Code"

    [Install in VS Code](https://vscode.dev/redirect?url=vscode%3A%2F%2Fchat-plugin%2Finstall%3Fsource%3DabhiTronix%252Ffast-mcp-gears%26plugin%3Dgears){ .md-button }

    <small>First set `FMM_ROOTS` to your media folder: [all steps](install/clients.md#install-as-a-plugin)</small>

=== "Cursor"

    ```sh
    git clone --depth 1 https://github.com/abhiTronix/fast-mcp-gears "$HOME/.cursor/plugins/local/gears"
    ```

    <small>First set `FMM_ROOTS` to your media folder: [all steps](install/clients.md#install-as-a-plugin)</small>

[Get started :lucide-arrow-right:](install/index.md){ .md-button .md-button--primary }
[Browse the tools](tools/index.md){ .md-button }

<p class="fmg-eyebrow">Also works with any MCP client</p>

<p class="fmg-clients">Copilot CLI · Claude Desktop · ChatGPT desktop · and more</p>

<a class="fmg-ph" href="https://www.producthunt.com/products/fast-mcp-gears?embed=true&amp;utm_source=badge-featured&amp;utm_medium=badge&amp;utm_campaign=badge-fast-mcp-gears" target="_blank" rel="noopener noreferrer"><img src="assets/producthunt.svg" alt="Find Fast MCP Gears on Product Hunt" width="222" height="54"></a>

</div>

<p class="fmg-eyebrow">See it work</p>

## A real session, real output.

<img src="assets/session.webp" alt="A recording of Claude Code beside two videos. Asked to fix the shaky bike ride ride.mp4 without black edges, Claude calls system_info, probe_media, stabilize_video and extract_frames; ride_stabilized.mp4, the file it made, then plays below the original, with about 70% less shake" loading="lazy" width="1280" height="832">

<small>Claude Code on the left; on the right, the clip and the video Claude made. The session is sped up.[^bike]</small>

<div class="grid cards fmg-two" markdown>

-   **Watch a video**

    <video controls muted playsinline preload="none" width="1280" height="720" poster="assets/watch-poster.webp" src="assets/watch.mp4" aria-label="An animation of a rocket launch video. Asked when the rocket lifts off, Claude first gets 16 moments of the video in one image, says that liftoff is somewhere around 19 to 23 seconds, looks at a frame every 0.2 seconds there, and answers: about 20 seconds"></video>

    Asked when the rocket lifts off, Claude looks at 16 moments in one image, then closer, and answers.[^rocket]

-   **Fix shaky footage**

    <video controls muted playsinline preload="none" width="1280" height="720" poster="assets/ride-poster.webp" src="assets/ride.mp4" aria-label="A bike ride filmed with a shaky camera. Asked to fix the shake without black edges, Claude runs stabilize_video; a white bar then slides across the ride, from the shaky picture to the stabilized one, with 70% less shake"></video>

    One sentence to Claude, and 70% less shake, measured on this 7-second clip.[^bike]

-   **Make it streamable**

    <video controls muted playsinline preload="none" width="1280" height="720" poster="assets/demo-stream-poster.webp" src="assets/demo-stream.mp4" aria-label="An animation about a short film. Asked to package it as HLS in 720p, 480p and 360p and to serve it, Claude runs package_adaptive_stream and serve_directory. The film then plays in a browser: on a slow connection it starts at 360p, and when the connection gets faster it moves up to 720p, which a magnified mountain top shows"></video>

    One HLS stream in three sizes. On a slow connection the browser starts at 360p, then moves up to 720p.[^spring]

-   **Watch it live**

    <video controls muted playsinline preload="none" width="1280" height="720" poster="assets/demo-live-poster.webp" src="assets/demo-live.mp4" aria-label="An animation with a storm seen from space. Asked to show the file live on a web page over MJPEG and over WebRTC, Claude opens it as a live source and starts both pages, which then play it in a browser"></video>

    A recording from the space station played as a live source, on a web page over MJPEG, then over WebRTC.[^earth]

</div>

<p class="fmg-eyebrow">01 · Prompts</p>

## One prompt per job. The tools chain themselves.

<p class="fmg-lead">A prompt is a short recipe: the agent probes the source first, then calls the tools in order. Clients show prompts as commands or in a menu; each one is offered when the groups it needs are on. The plugin also brings a <a href="prompts/#skill">skill</a>, so the agent can watch a video this way without you picking a prompt.</p>

<!-- generated by docs/gen_tools.py: edit the code, not this part -->

| Prompt | Arguments | Needs the groups | What it does |
|---|---|---|---|
| `watch_video` | `source` | `frames`, `inspect` | Watch a video and summarise it. |
| `fix_shaky_footage` | `source` | `edit`, `frames`, `inspect` | Stabilize a shaky video, choosing the best method on a short sample. |
| `make_streamable` | `source`, `platform` | `edit`, `inspect` | Package a video for adaptive streaming (DASH or HLS). |
| `go_live` | `source`, `destination` | `inspect`, `live` | Check a live source and broadcast it to a streaming server. |

<!-- end of generated part -->

<p class="fmg-eyebrow">02 · The tools</p>

## 43 tools in seven groups.

<p class="fmg-lead">Three groups are on by default; live sources, web servers, NetGear and raw FFmpeg are off until you turn them on.</p>

[View all tools :lucide-arrow-right:](tools/index.md){ .md-button }

<div class="grid cards" markdown>

-   <span class="fmg-tag">frames</span>

    **Watch and summarise**

    A storyboard puts a whole video in one image of its scenes, the cheapest way for a model to see it.

    `storyboard` · `grab_frame` · `analyze_video`

-   <span class="fmg-tag">edit</span>

    **Cut, convert and fix**

    Trim, join, speed up, cut out silence, add text or a watermark, make GIFs, swap audio, put videos side by side, transcode with GPU encoding where it works.

    `trim_video` · `transcode_video` · `compose_videos`

-   <span class="fmg-tag">edit</span>

    **Remove camera shake**

    With VidGear's stabilizers or FFmpeg's vid.stab, keeping the sound in sync.

    `stabilize_video`

-   <span class="fmg-tag">edit · serve</span>

    **Make it streamable**

    Package a video as DASH or HLS in several resolutions, and serve it to a player.

    `package_adaptive_stream` · `serve_directory`

-   <span class="fmg-tag">live</span>

    **Record or broadcast**

    A camera, a screen or a stream, to a file or to an RTMP, RTSP or SRT server.

    `start_recording` · `record_screen` · `start_restream`

-   <span class="fmg-tag">serve · network</span>

    **Watch live, anywhere**

    A live picture in a browser over MJPEG or WebRTC, or on another machine with NetGear.

    `start_preview_server` · `start_webrtc_server` · `start_netgear_sender`

</div>

<p class="fmg-eyebrow">03 · Why it works</p>

## Agents take the shortest path. The server keeps it safe.

<p class="fmg-lead">Every call is checked before FFmpeg runs, and results come back as files and images the agent can look at.</p>

<div class="grid cards fmg-two" markdown>

-   :lucide-shield-check:{ .lg } <span class="fmg-eyebrow">Safe by default</span>

    **Only the folders you name**

    Inputs stay inside `FMM_ROOTS`, private addresses are refused, outputs never replace a file unless asked. Devices and raw FFmpeg are off until you allow them. [Safety](safety.md)

-   :lucide-sliders-horizontal:{ .lg } <span class="fmg-eyebrow">Typed, not raw</span>

    **No command lines to get wrong**

    Scale, crop, rotate, text and the other filters are a typed list, validated and escaped by one compiler. Only the `expert` group takes raw FFmpeg options.

-   :lucide-timer-reset:{ .lg } <span class="fmg-eyebrow">Long jobs</span>

    **Edits that outlive a call**

    A long edit reports progress, then hands back a session to check on later. A failed or cancelled job leaves no partial file. [How tools work](tools/basics.md)

-   :lucide-eye:{ .lg } <span class="fmg-eyebrow">Made to be seen</span>

    **Results the model can check**

    Frames and storyboards come back as images, so the agent can look at what it made before it says it is done.

</div>

<div class="fmg-hero" markdown>

## Give your agent eyes for video.

[Get started :lucide-arrow-right:](install/index.md){ .md-button .md-button--primary }

</div>

Fast MCP Gears is licensed under [Apache-2.0](https://github.com/abhiTronix/fast-mcp-gears/blob/main/LICENSE). It builds on [VidGear](https://github.com/abhiTronix/vidgear), [DeFFcode](https://github.com/abhiTronix/deffcode), FFmpeg and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk): see [what powers the tools](tools/basics.md#what-powers-the-tools).

[^rocket]: Rocket footage: NASA (Artemis I), shortened to 32 seconds.
[^bike]: Bike footage, edited: [Sunset Trail, Southern California](https://www.youtube.com/watch?v=z-vdANxEQeg) by Ben Goyette, [Creative Commons Attribution](https://support.google.com/youtube/answer/2797468).
[^spring]: Film, cropped and shortened: [Spring](https://studio.blender.org/films/spring/), © Blender Foundation | cloud.blender.org/spring, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The slow connection is simulated.
[^earth]: Earth footage, cropped and shortened: [NASA](https://svs.gsfc.nasa.gov/30623).
