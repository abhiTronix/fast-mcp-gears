# Resources

| URI | Content |
|---|---|
| `fmm://system` | Same as `system_info`, as JSON |
| `fmm://sessions` | Same as `list_sessions`, as JSON |
| `fmm://sessions/{id}` | One job or live session, as JSON |
| `fmm://sessions/{id}/frame.jpg` | The newest picture of an open source |
| `fmm://outputs/{path}` | A file the server wrote (up to 64 MiB) |

Clients that support subscriptions hear about changes to the session resources, at most once a second.
