# `expert`

FFmpeg with options the model writes itself. Registered only when `expert` is in `FMM_TOOLSETS` **and** `FMM_ALLOW_RAW_FFMPEG=1`.

> [!WARNING]
>
> **Not a sandbox**
>
> The `expert` tools check inputs and outputs like all others and refuse options, formats and filters known to open files or addresses. These checks stop mistakes; they are not a sandbox, because FFmpeg has too many ways to open a file. Turn the group on only for a model and sources you trust. See [Safety](<https://abhitronix.github.io/fast-mcp-gears/latest/safety/index.md>).

### `run_ffmpeg`

Run FFmpeg with your own options, for what the other tools cannot do. Prefer those: they check their arguments and choose sensible settings.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `inputs` | list of [Input](<#input>), items ≤ 16 | required | In the order of their numbers in filter graphs. None for a graph that makes its own |
| `options` | list of string, items ≤ 200 | required | FFmpeg options, one list item per word and without shell quotes: \["-vf", "hflip", "-an"\]. Options and filters that open other files are refused |
| `output` | string | `null` | Output file path, relative to the output directory. Without it only the log comes back |
| `overwrite` | boolean | `false` |  |
| `background` | boolean | `false` | Return a session\_id at once instead of waiting; read the result with get\_session |

#### Input

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source` | string | required | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). |
| `options` | list of string, items ≤ 200 | `[]` | FFmpeg options for this input, such as \["-ss", "5"\] |

### `decode_custom`

See the first pictures that your own FFmpeg filter graph makes, without writing a file. Use it to try a graph before run\_ffmpeg.

*Hints: read-only, idempotent, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `inputs` | list of [Input](<#input>), items ≤ 16 | required | In the order of their numbers in filter graphs. None for a graph that makes its own |
| `options` | list of string, items ≤ 200 | required | FFmpeg options, one list item per word and without shell quotes: \["-vf", "hflip", "-an"\]. Options and filters that open other files are refused |
| `count` | integer, ≥ 1, ≤ 16 | `9` | Pictures to return; add fps=1 to the filter to space them |
| `return_as` | `"contact_sheet"`, `"images"` | `"contact_sheet"` | contact\_sheet = one numbered grid image |
| `max_dim` | integer, ≥ 64, ≤ 2048 | `768` | Longest side of the returned image, in pixels |
