# How tools work

Some things work the same for every tool: where they read and write, how long jobs and live sessions run, and how to read the reference pages.

## What powers the tools

![Your agent calls Fast MCP Gears over stdio or HTTP; the server runs each call through DeFFcode, VidGear or OpenCV, which drive FFmpeg](<https://abhitronix.github.io/fast-mcp-gears/latest/assets/how-it-works.webp>)

Your agent sends a tool call; the server checks it, runs it and sends back files, images or a session to watch. The work itself is done by open-source libraries:

| Library | What it does here |
| --- | --- |
| [MCP Python SDK](<https://github.com/modelcontextprotocol/python-sdk>) | Speaks MCP to your agent, over stdio or HTTP |
| [DeFFcode](<https://github.com/abhiTronix/deffcode>) | Probes sources and decodes frames |
| [VidGear](<https://github.com/abhiTronix/vidgear>) | Writes and records video, packages HLS and DASH, streams, serves to browsers and stabilises |
| [OpenCV](<https://opencv.org>) | Works on single frames: resizing, scene changes, storyboards and the images your agent sees |
| [FFmpeg](<https://ffmpeg.org>) | Decodes, filters and encodes underneath, with hardware encoders when your machine has them |

## Sources and outputs

A `source` is a file under `FMM_ROOTS`, or an `http(s)`, `rtsp(s)`, `rtmp(s)` or `srt` URL. Outputs are paths relative to `FMM_OUTPUT_DIR`; a tool does not replace an existing file unless it is called with `overwrite=true`. See [Safety](<https://abhitronix.github.io/fast-mcp-gears/latest/safety/index.md>) for what is refused.

## Long jobs

The `edit` tools, `analyze_video` and `storyboard` report progress and return their result when they finish. A run that takes longer than `FMM_MAX_SYNC_SECONDS` keeps going and returns a `session_id` instead. The newer tools also take `background=true` to return one at once.

A running job never expires; a finished one is kept for `FMM_SESSION_TTL` seconds after you last looked at it. Output appears under its final name only when it is complete, so a failed or cancelled job leaves no partial file and does not damage a file it was going to replace. Jobs stop when the server stops; [over HTTP](<https://abhitronix.github.io/fast-mcp-gears/latest/install/http/index.md>) they outlive the connection.

## Live sessions

A live session returns its `session_id` as soon as it runs, and uses the same three session tools. `close_session` is its normal end: a recording is finished and kept, a broadcast stops, a web server goes away.

A session also ends by itself when its source ends, after `max_duration` if you set one, after `FMM_MAX_LIVE_SECONDS`, or when nothing has used it for `FMM_SESSION_TTL` seconds. Recordings, broadcasts and viewers count as use of the source they read. When the server stops, recordings in progress are finished first.

## How to read the reference

Each group page lists the tools with the description the model reads, then a table of parameters made from the schema the server sends. *Hints* are the tool's MCP annotations, which clients use to decide when to ask you before a call: *open world* means it reaches outside this machine, such as a broadcast.

## Session tools

Always registered, whatever `FMM_TOOLSETS` says. The typed filter operations that several `edit` tools take follow them.

### `get_session`

Check on a long-running job or live session: status, progress, and the result (file links, images, live numbers). A finished session is forgotten some time after the last look (`expires_in_sec`).

*Hints: read-only, idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | session\_id returned by the tool that started the work |

### `list_sessions`

List live sessions and queued, running and recently finished jobs.

*Hints: read-only, idempotent.*

No parameters.

### `close_session`

End a live session, cancel a job, or drop a finished one, and return its final state. Closing a recording or stream finishes its files and keeps them; cancelling any other job removes its unfinished output.

*Hints: idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | session\_id returned by the tool that started the work |

### Filters

#### Crop

Crop to w x h at x,y (default: centred).

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"crop"` | required |  |
| `w` | integer, ≥ 1, ≤ 8192 | required |  |
| `h` | integer, ≥ 1, ≤ 8192 | required |  |
| `x` | integer, ≥ 0, ≤ 8192 | `null` |  |
| `y` | integer, ≥ 0, ≤ 8192 | `null` |  |

#### Deinterlace

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"deinterlace"` | required |  |

#### Denoise

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"denoise"` | required |  |
| `strength` | number, ≥ 0, ≤ 30 | `4.0` |  |

#### Effect

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"effect"` | required |  |
| `name` | `"jetcolor"`, `"ghosting"`, `"pixelate"`, `"bitplane"`, `"vectorscope"` | required |  |

#### Eq

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"eq"` | required |  |
| `brightness` | number, ≥ -1, ≤ 1 | `0.0` |  |
| `contrast` | number, ≥ -1000, ≤ 1000 | `1.0` |  |
| `saturation` | number, ≥ 0, ≤ 3 | `1.0` |  |

#### Fps

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"fps"` | required |  |
| `fps` | number, \> 0, ≤ 240 | required |  |

#### Grayscale

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"grayscale"` | required |  |

#### HFlip

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"hflip"` | required |  |

#### Reverse

Play backwards. Buffers every frame in memory: trim long inputs first.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"reverse"` | required |  |

#### Rotate

Rotate by any angle (frame size kept, corners filled black). Prefer `transpose` for 90° turns.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"rotate"` | required |  |
| `deg` | number, ≥ -360, ≤ 360 | required |  |

#### Scale

Resize. -1 keeps aspect, -2 keeps aspect rounded to an even size.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"scale"` | required |  |
| `w` | integer, ≥ -2, ≤ 8192 | `-2` |  |
| `h` | integer, ≥ -2, ≤ 8192 | `-2` |  |

#### Sharpen

amount \> 0 sharpens, \< 0 blurs.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"sharpen"` | required |  |
| `amount` | number, ≥ -2, ≤ 5 | `1.0` |  |

#### Text

Draw text, for the whole video or from `start` to `end` seconds. Place it with `position` or with `x` and `y` (needs an FFmpeg built with libfreetype: see `list_ffmpeg_capabilities`).

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"text"` | required |  |
| `text` | string, length ≥ 1, length ≤ 256, matching `^[^\x00-\x1f\x7f]*$` | required |  |
| `position` | `"top_left"`, `"top"`, `"top_right"`, `"center"`, `"bottom_left"`, `"bottom"`, `"bottom_right"` | `null` | Instead of x and y |
| `margin` | integer, ≥ 0, ≤ 1000 | `16` | Pixels between `position` and the edge |
| `x` | integer, ≥ 0, ≤ 8192 | `null` | Default 10 |
| `y` | integer, ≥ 0, ≤ 8192 | `null` | Default 10 |
| `size` | integer, ≥ 8, ≤ 256 | `24` |  |
| `color` | string, matching `^(#[0-9A-Fa-f]{6}\|[A-Za-z]{3,20})$` | `"white"` | A colour name or \#RRGGBB |
| `start` | number, ≥ 0 | `null` | Seconds; default: from the beginning |
| `end` | number, \> 0 | `null` | Seconds, first moment without the text; default: to the end |

#### Transpose

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"transpose"` | required |  |
| `dir` | `"clock"`, `"cclock"`, `"clock_flip"`, `"cclock_flip"` | `"clock"` |  |

#### Trim

Keep \[start, end) seconds of video and reset timestamps. Audio is not trimmed by this op.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"trim"` | required |  |
| `start` | number, ≥ 0 | `0` |  |
| `end` | number, \> 0 | `null` |  |

#### VFlip

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `op` | `"vflip"` | required |  |
