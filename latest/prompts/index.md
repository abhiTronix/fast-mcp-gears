# Prompts and resources

## Prompts

Prompts are short recipes that chain the tools. Clients show them as commands or in a menu. A prompt is offered only when the groups it needs are on.

| Prompt | Arguments | Needs the groups | What it does |
| --- | --- | --- | --- |
| `watch_video` | `source` | `frames`, `inspect` | Watch a video and summarise it. |
| `fix_shaky_footage` | `source` | `edit`, `frames`, `inspect` | Stabilize a shaky video, choosing the best method on a short sample. |
| `make_streamable` | `source`, `platform` | `edit`, `inspect` | Package a video for adaptive streaming (DASH or HLS). |
| `go_live` | `source`, `destination` | `inspect`, `live` | Check a live source and broadcast it to a streaming server. |

## Skill

`watch-video` holds the steps of the `watch_video` prompt as an [agent skill](<https://agentskills.io>). A prompt runs when you pick it; the agent loads a skill by itself when you ask something like *"What happens in demo.mp4?"*.

The [plugin](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#install-as-a-plugin>) brings the skill with it. If you added only the server, add the skill to your agent with:

```bash
npx skills add abhiTronix/fast-mcp-gears
```

The skill uses the tools of this server, so it does nothing without it.

## Resources

| URI | Content |
| --- | --- |
| `fmm://system` | Same as `system_info`, as JSON |
| `fmm://sessions` | Same as `list_sessions`, as JSON |
| `fmm://sessions/{id}` | One job or live session, as JSON |
| `fmm://sessions/{id}/frame.jpg` | The newest picture of an open source |
| `fmm://outputs/{path}` | A file the server wrote (up to 64 MiB) |

Clients that support subscriptions hear about changes to the session resources, at most once a second.
