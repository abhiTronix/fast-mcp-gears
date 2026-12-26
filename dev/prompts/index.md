# Prompts and resources

## Prompts

Prompts are short recipes that chain the tools. Clients show them as commands or in a menu. A prompt is offered only when the groups it needs are on.

| Prompt | Arguments | Needs the groups | What it does |
| --- | --- | --- | --- |
| `watch_video` | `source` | `frames`, `inspect` | Watch a video and summarise it. |
| `fix_shaky_footage` | `source` | `edit`, `frames`, `inspect` | Stabilize a shaky video, choosing the best method on a short sample. |
| `make_streamable` | `source`, `platform` | `edit`, `inspect` | Package a video for adaptive streaming (DASH or HLS). |
| `go_live` | `source`, `destination` | `inspect`, `live` | Check a live source and broadcast it to a streaming server. |

## Resources

| URI | Content |
| --- | --- |
| `fmm://system` | Same as `system_info`, as JSON |
| `fmm://sessions` | Same as `list_sessions`, as JSON |
| `fmm://sessions/{id}` | One job or live session, as JSON |
| `fmm://sessions/{id}/frame.jpg` | The newest picture of an open source |
| `fmm://outputs/{path}` | A file the server wrote (up to 64 MiB) |

Clients that support subscriptions hear about changes to the session resources, at most once a second.
