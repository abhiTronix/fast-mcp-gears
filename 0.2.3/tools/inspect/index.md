# `inspect`

Read-only facts about the server, its FFmpeg and your media. On by default. Call `system_info` first: it lists the readable roots, the output directory, the FFmpeg build and the enabled groups.

### `system_info`

Report versions (VidGear, DeFFcode, OpenCV, MCP), the FFmpeg binary and its build flags, which video encoders really work here (hardware and driver included), optional backends, display availability, enabled toolsets, readable roots, the output directory and limits. Call this first to learn what this server can do here.

*Hints: read-only, idempotent.*

No parameters.

### `list_ffmpeg_capabilities`

List what this FFmpeg build supports: video `encoders`, video `decoders`, `demuxers`, `pixfmts` (with bits per pixel), `protocols`, `hwaccels` or `filters`. `filter` keeps names containing that substring (case-insensitive). Listed means built in, not that the hardware or driver is there: see `video_encoders` in system\_info.

*Hints: read-only, idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `kind` | `"encoders"`, `"decoders"`, `"demuxers"`, `"pixfmts"`, `"protocols"`, `"hwaccels"`, `"filters"` | required |  |
| `filter` | string | `null` |  |

### `probe_media`

Inspect a video or audio source: resolution, fps, pixel format, codec and profile, duration, frame count, bitrates, rotation, SAR/DAR, colour/HDR, field order and audio. `full` adds every stream, tags, chapters and programs. `warnings` lists what needs a filter op (interlaced, anamorphic, ...).

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `detail` | `"summary"`, `"full"` | `"summary"` |  |

### `list_capture_devices`

List cameras (with the index to capture from) and monitors (index 0 = all monitors; Windows captures only one at a time). Capturing needs FMM\_ALLOW\_DEVICES=1 (`devices_allowed`).

*Hints: read-only, idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `kind` | `"cameras"`, `"monitors"`, `"all"` | `"all"` |  |
