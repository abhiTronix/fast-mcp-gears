# Performance

Measured on 2026-12-16 with a 30-second 1080p test clip on a laptop CPU (Core i7-13620H, WSL2, FFmpeg 6.1, no GPU). Run [`benchmarks/bench.py`](<https://github.com/abhiTronix/fast-mcp-gears/blob/main/benchmarks/bench.py>) for your own numbers.

## Encoding

| Transcode to H.264 (`veryfast`) | Frames per second | Used by |
| --- | --- | --- |
| One FFmpeg process | 250 | `transcode_video` and most `edit` tools |
| Through Python as BGR frames | 146 | `stabilize_video` with ASW or Kalman, before its own work |
| Through Python as YUV frames | 213 | No tool yet, for comparison |

`grab_frame` takes about 0.3 seconds, at the start or the end of the clip.

## Image tokens

A contact sheet costs a model far less than separate pictures, because its tiles are smaller. Image tokens for `extract_frames`, by Claude's rule of one token for each 28×28 pixels:

| Frames | Contact sheet (default) | `return_as="images"` |
| --- | --- | --- |
| 4 | 299 | 3,108 |
| 9 | 700 | 6,993 |
| 16 | 777 | 12,432 |
