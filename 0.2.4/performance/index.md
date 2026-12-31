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

## Finding something short

Does an agent notice a card that is on screen for a moment? Measured on 2026-12-30 with Claude Code and Sonnet, 10 runs for each row. Every run asks *"Watch media/clip.mp4 and tell me what happens in it."* The clip is 56 seconds of title slides, with the card at a different time in each run.

| Card on screen | Version | Without the skill | With the `watch-video` skill |
| --- | --- | --- | --- |
| 1.2 seconds | 0.2.2 | 10 of 10 | 10 of 10 |
| 1.2 seconds | 0.2.3 | 10 of 10 | 10 of 10 |
| 0.4 seconds | 0.2.2 | 6 of 10 | 5 of 10 |
| 0.4 seconds | 0.2.3 | 10 of 10 | 10 of 10 |

In 0.2.2 the agent took a picture every second, which catches a 0.4-second card about half the time. Since 0.2.3, `storyboard` puts pictures on sudden changes and lists the parts it has no picture of. A run cost $0.04 to $0.07, the same before and after.

These are plain generated slides and one model, so expect less from real footage. Something small or gradual, such as a line of text fading in, does not count as a sudden change and can still be missed.

Run [`benchmarks/agent_eval.py`](<https://github.com/abhiTronix/fast-mcp-gears/blob/main/benchmarks/agent_eval.py>) for your own numbers. It needs a logged-in Claude Code and costs money.
