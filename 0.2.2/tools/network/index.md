# `network`

Send the pictures of an open source to another machine with VidGear's [NetGear](<https://abhitronix.github.io/vidgear/latest/gears/netgear/>), without sound. Off by default: add `network` to `FMM_TOOLSETS`, together with `live`.

## Connecting two machines

Start the receiver first, then the sender with the same `pattern`, `protocol` and `secure`. A receiver listens on `FMM_BIND_HOST`, so to reach it from another machine set that to its network address; the sender needs `FMM_ALLOW_PRIVATE_URLS=1` for an address in your own network.

For `secure`, call `generate_netgear_keys` on one machine and copy the folder it names to the same place on the other. Without `secure`, pictures go unencrypted, and anyone who can reach the port can send to it.

`ssh_tunnel` uses your `ssh` command and only logs in with keys that work without a question (an agent or `~/.ssh/config`). It is not available on Windows.

`start_netgear_async` talks to programs that use VidGear's `NetGear_Async` (0.3.8 or newer) and needs the [`live` extra](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#the-live-extra>).

## Reference

### `start_netgear_sender`

Send an open\_source session's pictures to a NetGear receiver on another machine: this server's start\_netgear\_receiver, or any VidGear program. Start the receiver first. Returns a session\_id; close\_session ends it and tells the receiver.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | From open\_source; its pictures are sent, without sound |
| `ports` | list of (integer, ≥ 1, ≤ 65535), items ≥ 1, items ≤ 9 | required | The receiver's port, or one port for each of several receivers |
| `address` | string, matching `^[A-Za-z0-9][A-Za-z0-9.-]*$` | `null` | The receiver's host name or IPv4 address; needed for tcp |
| `protocol` | `"tcp"`, `"ipc"` | `"tcp"` | ipc = between two servers on this machine |
| `pattern` | `"pair"`, `"req_rep"`, `"pub_sub"`, `"push_pull"` | `"pair"` | Same on both ends. pair and req\_rep confirm every frame, pub\_sub and push\_pull are faster. With several receivers, pub\_sub gives all of them every frame; req\_rep and push\_pull share the frames out |
| `multi_server` | boolean | `false` | The receiver has several ports, for several senders |
| `secure` | `"stonehouse"`, `"ironhouse"` | `null` | Encrypt. stonehouse: the sender knows the receiver's key; ironhouse: both know each other's. Same on both ends, with the same keys from generate\_netgear\_keys |
| `jpeg_quality` | integer, ≥ 10, ≤ 100 | `90` | null = raw, which is far bigger |
| `ssh_tunnel` | string, matching `^([A-Za-z0-9_][\w.-]*@)?[A-Za-z0-9][A-Za-z0-9.-]*(:\d{1,5})?$` | `null` | user@host\[:port\] to go through; address is then as seen from there. Only with keys that ssh uses without asking (agent or \~/.ssh/config), not on Windows |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |

### `start_netgear_receiver`

Listen for the pictures of a NetGear sender, or of several as one grid. Returns a session\_id at once; when pictures arrive it works like one from open\_source: read\_frames, start\_recording, start\_preview\_server. It listens on this machine only, unless the server was set up otherwise. It ends when the senders do, with close\_session, or when nothing has used it for a while.

*Hints: open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `ports` | list of (integer, ≥ 1, ≤ 65535), items ≥ 1, items ≤ 9 | required | Port to listen on, or one port for each of several senders |
| `protocol` | `"tcp"`, `"ipc"` | `"tcp"` | ipc = between two servers on this machine |
| `pattern` | `"pair"`, `"req_rep"`, `"pub_sub"`, `"push_pull"` | `"pair"` | Same on both ends. pair and req\_rep confirm every frame, pub\_sub and push\_pull are faster. With several receivers, pub\_sub gives all of them every frame; req\_rep and push\_pull share the frames out |
| `multi_client` | boolean | `false` | The sender has several receivers; this is one of them |
| `secure` | `"stonehouse"`, `"ironhouse"` | `null` | Encrypt. stonehouse: the sender knows the receiver's key; ironhouse: both know each other's. Same on both ends, with the same keys from generate\_netgear\_keys |
| `allowed_ips` | list of string, items ≥ 1, items ≤ 64 | `null` | Only accept senders with these IP addresses; needs secure |

### `start_netgear_async`

Send or receive pictures like start\_netgear\_sender and start\_netgear\_receiver, for programs that use VidGear's NetGear\_Async (0.3.8 or newer), which speaks another format. Frames go uncompressed, so it wants a fast network. Between two of these servers, the other two tools are the better choice.

*Hints: destructive, open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `role` | `"send"`, `"receive"` | required |  |
| `port` | integer, ≥ 1, ≤ 65535 | required |  |
| `session_id` | string | `null` | role=send: the open\_source session to send |
| `address` | string, matching `^[A-Za-z0-9][A-Za-z0-9.-]*$` | `null` | The receiver's host name or IPv4 address; needed for tcp |
| `protocol` | `"tcp"`, `"ipc"` | `"tcp"` | ipc = between two servers on this machine |
| `pattern` | `"pair"`, `"req_rep"`, `"pub_sub"`, `"push_pull"` | `"pair"` | Same on both ends. pair and req\_rep confirm every frame, pub\_sub and push\_pull are faster. With several receivers, pub\_sub gives all of them every frame; req\_rep and push\_pull share the frames out |
| `secure` | `"stonehouse"`, `"ironhouse"` | `null` | Encrypt. stonehouse: the sender knows the receiver's key; ironhouse: both know each other's. Same on both ends, with the same keys from generate\_netgear\_keys |
| `max_duration` | number, \> 0 | `null` | Stop by itself after this many seconds |

### `generate_netgear_keys`

Make the key pairs for NetGear's secure modes, or show which ones this machine has. Both ends need the same folder, so it must be copied once over a safe channel. Secret keys are never returned.

*Hints: destructive.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `overwrite` | boolean | `false` | Replace existing keys. Machines with the old ones can no longer connect |
