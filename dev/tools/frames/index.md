# `frames`

Images for the model. On by default.

A contact sheet costs a model far less than separate pictures, because its tiles are smaller: see [Performance](<https://abhitronix.github.io/fast-mcp-gears/latest/performance/index.md>). `storyboard` is the cheapest way for a model to watch a whole video.

`capture_screenshot` and `capture_camera_snapshot` exist only with `FMM_ALLOW_DEVICES=1`.

### `grab_frame`

See one frame of a video at `at_sec` seconds, as an image.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `at_sec` | number, ≥ 0 | `0` |  |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `768` | Longest side of the returned image, in pixels |
| `save_as` | string | `null` | Also save at full size. Output file path, relative to the output directory. |
| `overwrite` | boolean | `false` |  |

### `extract_frames`

See several moments of a video. Pick frames by explicit `timestamps`, one `every_sec` seconds, or `count` evenly spaced (default 9). Returned as one labelled contact sheet (default, cheapest), separate `images`, or JPEG `files` in the output directory (`return_as`).

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `timestamps` | list of (number, ≥ 0), items ≤ 64 | `null` |  |
| `every_sec` | number, \> 0 | `null` |  |
| `count` | integer, ≥ 1, ≤ 64 | `9` |  |
| `return_as` | `"contact_sheet"`, `"images"`, `"files"` | `"contact_sheet"` |  |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `1024` | Longest side of the returned image, in pixels |
| `save_dir` | string | `null` | Folder for return\_as=files, relative to the output directory |
| `overwrite` | boolean | `false` |  |

### `extract_keyframes`

See the first `limit` keyframes after `start`, with their timestamps. Very fast, because nothing else is decoded; keyframes are also the points where trim\_video can cut without re-encoding.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `start` | number, ≥ 0 | `0` | Skip to this second, to read on after a previous call |
| `limit` | integer, ≥ 1, ≤ 64 | `16` |  |
| `return_as` | `"contact_sheet"`, `"images"`, `"files"` | `"contact_sheet"` |  |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `1024` | Longest side of the returned image, in pixels |
| `save_dir` | string | `null` | Folder for return\_as=files, relative to the output directory |
| `overwrite` | boolean | `false` |  |

### `frame_timeline`

List single frames with timestamp, type (I/P/B) and keyframe flag, one page at a time. For a summary of a whole video use analyze\_video.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `start` | number, ≥ 0 | `0` |  |
| `end` | number, \> 0 | `null` |  |
| `limit` | integer, ≥ 1, ≤ 1000 | `120` |  |

### `analyze_video`

Measure a whole video: scene cuts, black and frozen parts, variable frame rate, and GOP structure (keyframe distance, I/P/B counts). Numbers only; use storyboard to see the scenes.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `checks` | list of (`"scenes"`, `"black"`, `"frozen"`, `"vfr"`, `"gop"`), items ≥ 1 | `null` | Default: all |
| `scene_threshold` | number, \> 0, \< 1 | `0.3` | Lower finds more cuts (FFmpeg scene score) |
| `sample_fps` | number, \> 0, ≤ 240 | `null` | Look at fewer frames per second; not possible with vfr and gop |
| `min_range_sec` | number, \> 0 | `0.5` | Shortest black or frozen part to report |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `storyboard`

Watch a whole video in one image: a grid with pictures from every scene, each labelled with scene number and time, plus the list of scenes and of the parts it has no picture of. The cheapest way to understand a video, but it can miss something short; look closer with grab\_frame or extract\_frames.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `max_tiles` | integer, ≥ 1, ≤ 36 | `16` |  |
| `scene_threshold` | number, \> 0, \< 1 | `0.3` | Lower finds more cuts (FFmpeg scene score) |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `1280` | Longest side of the returned image, in pixels |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `capture_screenshot`

Take a screenshot of a monitor, or a region of it, as an image.

*Hints: read-only, idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `monitor` | integer, ≥ 0 | `null` | Monitor index from list\_capture\_devices; 0 = all, default primary |
| `region` | [Region](<#region>) | `null` |  |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `1024` | Longest side of the returned image, in pixels |

#### Region

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `left` | integer, ≥ 0 | required |  |
| `top` | integer, ≥ 0 | required |  |
| `width` | integer, ≥ 1 | required |  |
| `height` | integer, ≥ 1 | required |  |

### `capture_camera_snapshot`

Take one picture with a camera.

*Hints: read-only, idempotent.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `device` | integer, ≥ 0 | `0` | Camera index from list\_capture\_devices |
| `warmup_frames` | integer, ≥ 0, ≤ 60 | `5` |  |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `768` | Longest side of the returned image, in pixels |
