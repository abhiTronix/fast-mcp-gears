# `edit`

One FFmpeg process per edit, except the ASW and Kalman stabilizers, which pass the frames through Python. Each tool is a [job](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#long-jobs>) and returns its file as a resource link. On by default.

## Hardware encoding

Hardware encoding needs an FFmpeg build, a GPU and a driver that support it. `system_info` tries each hardware encoder and reports `ok` or the reason it cannot be used, such as a missing driver. `transcode_video` makes the same check first and refuses with that reason; it never switches to the CPU on its own.

## Stabilizers

`stabilize_video` has three modes. `asw` and `kalman` are VidGear's stabilizers and also work on live sources. `vidstab` runs FFmpeg's two-pass vid.stab, works on files only and needs an FFmpeg built with libvidstab: check for the `vidstabdetect` filter with `list_ffmpeg_capabilities`. The `fix_shaky_footage` [prompt](<https://abhitronix.github.io/fast-mcp-gears/latest/prompts/index.md>) compares them on a short sample.

## Reference

### `trim_video`

Cut \[start, end) seconds out of a video. Fast stream copy by default (starts at the keyframe before `start`); `accurate=true` re-encodes (H.264/AAC) for an exact cut.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `output` | string | required | Output file path, relative to the output directory. |
| `start` | number, ≥ 0 | `0` |  |
| `end` | number, \> 0 | `null` | Default: end of the source |
| `accurate` | boolean | `false` | Re-encode for a frame-exact cut; default copies streams and cuts on keyframes |
| `overwrite` | boolean | `false` |  |

### `video_to_gif`

Make an animated GIF (looping, palette-optimised) from part of a video.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `output` | string | required | Output file path, relative to the output directory. |
| `start` | number, ≥ 0 | `0` |  |
| `end` | number, \> 0 | `null` |  |
| `fps` | integer, ≥ 1, ≤ 30 | `12` |  |
| `width` | integer, ≥ 16, ≤ 1920 | `480` |  |
| `overwrite` | boolean | `false` |  |

### `generate_test_video`

Generate a synthetic H.264 test video from an FFmpeg pattern, optionally with a tone.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `output` | string | required | Output file path, relative to the output directory. |
| `pattern` | `"testsrc2"`, `"smptebars"`, `"mandelbrot"`, `"life"`, `"sierpinski"`, `"gradients"` | `"testsrc2"` |  |
| `duration` | number, \> 0, ≤ 600 | `5` |  |
| `width` | integer, ≥ 16, ≤ 3840, multiple of 2 | `1280` |  |
| `height` | integer, ≥ 16, ≤ 2160, multiple of 2 | `720` |  |
| `fps` | integer, ≥ 1, ≤ 120 | `30` |  |
| `with_audio` | boolean | `false` | Add a 440 Hz sine tone |
| `overwrite` | boolean | `false` |  |

### `extract_audio`

Extract the audio track of a video. `copy` keeps the original audio without re-encoding (the container must support its codec, e.g. AAC in .m4a/.mka).

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `output` | string | required | Output file path, relative to the output directory. The extension picks the container (.m4a, .mp3, .opus, .flac, .wav, .mka). |
| `codec` | `"copy"`, `"aac"`, `"mp3"`, `"opus"`, `"flac"`, `"wav"` | `"copy"` |  |
| `overwrite` | boolean | `false` |  |

### `replace_audio`

Replace a video's audio with another track. Video is copied as is; audio is encoded to AAC; the result ends with the shorter input.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `video` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `audio` | string | required | Audio source (file or URL); its first audio track is used |
| `output` | string | required | Output file path, relative to the output directory. |
| `offset_sec` | number, ≥ -3600, ≤ 3600 | `0` | Delay (+) or advance (-) the audio |
| `overwrite` | boolean | `false` |  |

### `images_to_video`

Turn an image sequence, or a single still, into an H.264 video. Optional typed `filters` (scale, crop, text, ...) apply to every frame.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `pattern` | string | required | Images under the readable roots: a numbered sequence (frames/img\_%03d.png), a glob (frames/\*.jpg, not on Windows) or one image (cover.png, shown for `duration` seconds). |
| `output` | string | required | Output file path, relative to the output directory. |
| `fps` | number, \> 0, ≤ 120 | `25` |  |
| `duration` | number, \> 0, ≤ 3600 | `5` | Only for a single image |
| `filters` | list of [filter op](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#filters>) | `null` |  |
| `overwrite` | boolean | `false` |  |

### `transcode_video`

Convert a video: codec, quality or bitrate, container, audio, `speed` (faster or slower), and typed `filters` (scale, crop, fps, deinterlace, text, ...). Reports progress; a long run returns a session\_id.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `output` | string | required | Output file path, relative to the output directory. The extension picks the container (.mp4, .mkv, .webm). |
| `video_codec` | `"h264"`, `"hevc"`, `"av1"`, `"vp9"`, `"copy"` | `"h264"` | copy = change only the container or audio |
| `crf` | integer, ≥ 0, ≤ 63 | `null` | Quality, lower is better; default suits the codec. Not with bitrate |
| `bitrate` | string, matching `^\d+(\.\d+)?[kM]$` | `null` | Such as 2500k or 4M |
| `preset` | `"ultrafast"`, `"superfast"`, `"veryfast"`, `"faster"`, `"fast"`, `"medium"`, `"slow"`, `"slower"`, `"veryslow"` | `null` | h264/hevc speed against size; default veryfast |
| `filters` | list of [filter op](<https://abhitronix.github.io/fast-mcp-gears/latest/tools/basics/index.md#filters>) | `null` | Applied to the video in order |
| `speed` | number, ≥ 0.25, ≤ 4 | `1` | 2 = twice as fast, 0.5 = half as fast; the sound follows and keeps its pitch. Times in `filters` stay those of the source |
| `audio` | `"copy"`, `"aac"`, `"opus"`, `"drop"` | `"aac"` | .webm needs opus |
| `hw` | `"none"`, `"nvenc"`, `"vaapi"`, `"qsv"` | `"none"` | Hardware encoder; video\_encoders in system\_info says which ones work here |
| `stream_index` | integer, ≥ 0 | `0` | Which video stream, if there are several |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `stabilize_video`

Remove camera shake (H.264/AAC output, audio kept in sync). Slower than the other edit tools: try it on a few seconds cut with trim\_video first.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `output` | string | required | Output file path, relative to the output directory. |
| `mode` | `"asw"`, `"kalman"`, `"vidstab"` | `"asw"` | asw = smoothest, looks ahead; kalman = reacts at once, better for fast pans; vidstab = FFmpeg's vid.stab, measures the whole clip first (files only, needs libvidstab) |
| `smoothing_radius` | integer, ≥ 3, ≤ 120 | `25` | asw and vidstab: frames to average over |
| `process_noise` | number, \> 0, ≤ 10 | `0.004` | kalman: higher follows motion faster |
| `measurement_noise` | number, \> 0, ≤ 100 | `0.25` | kalman: higher smooths more |
| `shakiness` | integer, ≥ 1, ≤ 10 | `5` | vidstab: how shaky the video is, 10 = very |
| `crop_n_zoom` | boolean | `false` | Hide the moving black edges by zooming in |
| `border_size` | integer, ≥ 0, ≤ 1000 | `null` | asw and kalman: pixels to crop (crop\_n\_zoom, default 5%) or to add around the frame |
| `border_type` | `"black"`, `"reflect"`, `"reflect_101"`, `"replicate"`, `"wrap"` | `"black"` | What fills the edges without crop\_n\_zoom; vidstab: black only |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `remove_silence`

Find the silent parts of a video and cut them out, picture and sound together (jump cuts). H.264/AAC output.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A video file with sound, under the readable roots |
| `output` | string | required | Output file path, relative to the output directory. |
| `threshold_db` | number, ≥ -90, ≤ -5 | `-30` | Sound below this is silence; raise it, such as to -25, for a noisy recording |
| `min_silence_sec` | number, ≥ 0.1, ≤ 60 | `0.5` | Shorter pauses stay |
| `keep_sec` | number, ≥ 0, ≤ 5 | `0.1` | Silence left at each side of a cut, so no word is clipped |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `compose_videos`

Combine videos into one: side by side, stacked, in a grid, picture-in-picture, or one after the other with hard cuts or crossfades. Every video is fitted into the same cell size (letterboxed) at the first one's frame rate; shorter videos hold their last frame.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `sources` | list of string, items ≥ 2, items ≤ 16 | required |  |
| `output` | string | required | Output file path, relative to the output directory. |
| `layout` | `"side_by_side"`, `"stack"`, `"grid"`, `"pip"`, `"cut"`, `"crossfade"` | required | pip = the second video small over the first; cut = one after the other, joined exactly; crossfade = the same, blended into each other |
| `width` | integer, ≥ 16, ≤ 3840, multiple of 2 | `null` | Size of each cell; default from the first video |
| `height` | integer, ≥ 16, ≤ 2160, multiple of 2 | `null` |  |
| `position` | `"top_left"`, `"top"`, `"top_right"`, `"center"`, `"bottom_left"`, `"bottom"`, `"bottom_right"` | `"bottom_right"` | pip only |
| `margin` | integer, ≥ 0, ≤ 1000 | `16` | pip only: pixels from the edge |
| `scale` | number, \> 0, ≤ 1 | `0.3` | pip only: width relative to the first video |
| `fade_sec` | number, \> 0, ≤ 10 | `1.0` | crossfade only |
| `audio_from` | integer, ≥ 0 | `0` | Index of the source whose audio is kept, null for silence. cut and crossfade keep the sound of all |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `add_watermark`

Put a logo over a whole video. Audio is copied.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `image` | string | required | Logo image under the readable roots; transparency is kept |
| `output` | string | required | Output file path, relative to the output directory. |
| `position` | `"top_left"`, `"top"`, `"top_right"`, `"center"`, `"bottom_left"`, `"bottom"`, `"bottom_right"` | `"bottom_right"` |  |
| `scale` | number, \> 0, ≤ 1 | `0.15` | Logo width relative to the video's |
| `opacity` | number, \> 0, ≤ 1 | `0.8` |  |
| `margin` | integer, ≥ 0, ≤ 1000 | `16` | Pixels between `position` and the edge |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

### `package_adaptive_stream`

Package a video file for adaptive streaming: a DASH or HLS manifest plus H.264/AAC segments, in one or more resolutions (`ladder`).

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A video file under the readable roots (no URLs) |
| `output_dir` | string | required | New folder for the manifest and segments, relative to the output directory |
| `format` | `"dash"`, `"hls"` | `"hls"` |  |
| `ladder` | list of [Rendition](<#rendition>), items ≤ 8 | `null` | Extra renditions; the source's own resolution is always included |
| `segment_type` | `"mpegts"`, `"fmp4"` | `"mpegts"` | hls only |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

#### Rendition

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `resolution` | string, matching `^[1-9]\d{1,3}x[1-9]\d{1,3}$` | required | Such as 1280x720 |
| `video_bitrate` | string, matching `^\d+(\.\d+)?[kM]$` | required | Such as 3M or 800k |
