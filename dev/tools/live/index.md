# `live`

Live sources and broadcasts. Off by default: add `live` to `FMM_TOOLSETS`. Every tool except `read_frames` and `monitor_stream` starts a [live session](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#live-sessions>).

`open_source` has no sound, so anything made from its session is silent: a broadcast gets silence, a recording can add a microphone. With a `source` instead of a `session_id`, the sound is kept.

`record_screen` exists only with `FMM_ALLOW_DEVICES=1`. `start_virtual_camera` also needs Linux and the [v4l2loopback](<https://github.com/umlaeute/v4l2loopback>) kernel module.

## Stream keys

Stream keys never go into a tool call. Set `FMM_SECRET_YOUTUBE=<key>` on the server and pass `stream_key_ref: "YOUTUBE"`; the key is added to the end of the URL, or where the URL says `{key}`. It is replaced with `***` in every result and log.

## Reference

### `open_source`

Open a live source (stream, camera, screen, or a file played at normal speed) and keep it open. Returns a session\_id: look at it with read\_frames, or pass it to start\_recording, start\_restream, start\_live\_adaptive\_stream or start\_preview\_server. It carries pictures only, no sound. It closes with close\_session, or when nothing has used it for a while.

*Hints: open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string or [Camera](<#camera>) or [PiCamera](<#picamera>) or [Screen](<#screen>) or [Pattern](<#pattern>) | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). Or {"camera": 0}, {"pi\_camera": 0}, {"screen": 1}, or {"pattern": "testsrc2"} for a test one |
| `resolution` | string, matching `^[1-9]\d{1,3}x[1-9]\d{1,3}$` | `null` | Resize to this, such as 1280x720 |
| `fps` | integer, ≥ 1, ≤ 120 | `null` | Default: the source's own; 15 for a screen |
| `stabilize` | `"kalman"`, `"asw"` | `null` | Remove camera shake: kalman has no delay, asw is smoother but lags |

#### Camera

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `camera` | integer, ≥ 0 | required | Index from list\_capture\_devices. Needs FMM\_ALLOW\_DEVICES=1 |

#### Pattern

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `pattern` | `"testsrc2"`, `"smptebars"`, `"mandelbrot"`, `"life"`, `"sierpinski"`, `"gradients"` | required | A moving test picture |
| `width` | integer, ≥ 16, ≤ 3840, multiple of 2 | `1280` |  |
| `height` | integer, ≥ 16, ≤ 2160, multiple of 2 | `720` |  |

#### PiCamera

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `pi_camera` | integer, ≥ 0 | required | Raspberry Pi camera module. Needs FMM\_ALLOW\_DEVICES=1 |
| `controls` | object of boolean or integer or number or list of number | `{}` | libcamera controls, such as {"ExposureTime": 10000, "AnalogueGain": 2.0}; ones that the sensor lacks are ignored |

#### Screen

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `screen` | integer, ≥ 0 | required | Monitor index, 0 = all, 1 = primary. Needs FMM\_ALLOW\_DEVICES=1 |
| `region` | [Region](<#region>) | `null` |  |

#### Region

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `left` | integer, ≥ 0 | required |  |
| `top` | integer, ≥ 0 | required |  |
| `width` | integer, ≥ 1 | required |  |
| `height` | integer, ≥ 1 | required |  |

### `read_frames`

See what an open source shows right now: its newest frame, or `count` frames from now on.

*Hints: read-only, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | From open\_source |
| `count` | integer, ≥ 1, ≤ 16 | `1` |  |
| `interval_ms` | integer, ≥ 0, ≤ 10000 | `500` | Time between frames |
| `return_as` | `"contact_sheet"`, `"images"` | `"contact_sheet"` | contact\_sheet = one labelled grid image |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `768` | Longest side of the returned image, in pixels |

### `start_recording`

Record a live stream (with its audio) or an open\_source session to a file. Returns a session\_id; close\_session ends the recording and returns the finished file.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `output` | string | required | Output file path, relative to the output directory. |
| `source` | string | `null` | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). Give this or session\_id |
| `session_id` | string | `null` | An open\_source session, used instead of source. It has no audio |
| `video_codec` | `"copy"`, `"h264"` | `"copy"` | copy = the source's own quality, no CPU load; h264 = encode. A session is always h264 |
| `microphone` | string, matching `^((plug)?hw:\d+(,\d+)?\|[^:\x00-\x1f\x7f]+)$` | `null` | Also record this microphone: `default` or a PulseAudio/ALSA (`hw:0`) name on Linux, a device name on Windows, an index on macOS. Needs FMM\_ALLOW\_DEVICES=1 |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |
| `overwrite` | boolean | `false` |  |

### `monitor_stream`

Watch a stream for some time and report its health: real frame rate, stalls, drops, and black or frozen picture, plus the last frame. It reconnects when the stream drops.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `duration_sec` | number, ≥ 1, ≤ 3600 | `10` |  |
| `stall_sec` | number, ≥ 0.2, ≤ 60 | `1` | A longer wait for a frame counts as a stall |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `start_restream`

Broadcast a source or an open\_source session to a streaming server (YouTube, Twitch, or your own). Sends H.264 and AAC; sound is silence when there is none. This makes the picture public on that server until close\_session is called. Returns a session\_id once data flows.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `url` | string | required | rtmp(s), rtsp(s), srt or udp destination, without the key, such as rtmp://a.rtmp.youtube.com/live2 |
| `source` | string | `null` | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). Give this or session\_id |
| `session_id` | string | `null` | An open\_source session, used instead of source. It has no audio |
| `stream_key_ref` | string | `null` | Name of the stream key: X for FMM\_SECRET\_X. It is added as the last part of the URL, or where the URL says {key}. Never put the key itself in a tool call |
| `video_bitrate` | string, matching `^\d+(\.\d+)?[kM]$` | `"3M"` | Such as 3M or 800k |
| `video_codec` | `"h264"`, `"copy"` | `"h264"` | copy sends the source's own H.264 video without re-encoding; only with source |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |

### `start_live_adaptive_stream`

Turn a source or an open\_source session into a live HLS or DASH stream: a folder that always holds the last few segments. Returns a session\_id once it can be played; serve the folder with serve\_directory. close\_session ends the stream and leaves the last segments.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `output_dir` | string | required | New folder for the manifest and segments, relative to the output directory |
| `source` | string | `null` | A file under the readable roots (played at normal speed) or a live stream URL. Give this or session\_id |
| `session_id` | string | `null` | An open\_source session, used instead of source. It has no audio |
| `format` | `"hls"`, `"dash"` | `"hls"` |  |
| `ladder` | list of [Rendition](<#rendition>), items ≤ 4 | `null` | Extra renditions; the source's own resolution is always included |
| `segment_sec` | integer, ≥ 1, ≤ 10 | `2` | Shorter means less delay |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |

#### Rendition

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `resolution` | string, matching `^[1-9]\d{1,3}x[1-9]\d{1,3}$` | required | Such as 1280x720 |
| `video_bitrate` | string, matching `^\d+(\.\d+)?[kM]$` | required | Such as 3M or 800k |

### `record_screen`

Record a monitor, or a region of it, to an H.264 file, optionally with a microphone. Returns a session\_id; close\_session ends the recording and returns the finished file.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `output` | string | required | Output file path, relative to the output directory. |
| `screen` | integer, ≥ 0 | `1` | Monitor index from list\_capture\_devices; 0 = all |
| `region` | [Region](<#region>) | `null` |  |
| `fps` | integer, ≥ 1, ≤ 60 | `15` |  |
| `microphone` | string, matching `^((plug)?hw:\d+(,\d+)?\|[^:\x00-\x1f\x7f]+)$` | `null` | Also record this microphone: `default` or a PulseAudio/ALSA (`hw:0`) name on Linux, a device name on Windows, an index on macOS. Needs FMM\_ALLOW\_DEVICES=1 |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |
| `overwrite` | boolean | `false` |  |

### `start_virtual_camera`

Show an open\_source session as a camera that other programs on this Linux machine can use, such as a video call. Needs the v4l2loopback kernel module. Returns a session\_id; close\_session ends it.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | From open\_source; its pictures are sent, without sound |
| `device` | integer, ≥ 0, ≤ 255 | required | N of the v4l2loopback device /dev/videoN |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |
