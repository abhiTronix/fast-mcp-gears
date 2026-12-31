# `serve`

Small web servers on this machine. Off by default: add `serve` to `FMM_TOOLSETS`.

They listen on `FMM_BIND_HOST` (`127.0.0.1` by default). Current Chrome and Safari play an HLS manifest URL directly; VLC and FFmpeg play both HLS and DASH. `start_webrtc_server` needs the [`live` extra](<https://abhitronix.github.io/fast-mcp-gears/latest/install/clients/index.md#the-live-extra>).

A page that is neither on this machine nor on HTTPS cannot fetch from `localhost`; that is a browser rule.

### `serve_directory`

Serve a folder of the output directory over HTTP, so that a player can open a DASH or HLS stream. Anyone with the URL can read the folder; it is reachable from this machine only, unless the server was set up otherwise. Returns a session\_id; close\_session stops it, and so does not using it for a while.

*Hints: open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `directory` | string | required | A folder in the output directory, such as a DASH/HLS one |
| `port` | integer, ≥ 0, ≤ 65535 | `0` | 0 = any free port |

### `start_preview_server`

Show a live picture on a web page (WebGear). With session\_id, any number of people can watch while the session is used for other things too. With source, the page plays it for one viewer. Reachable from this machine only, unless the server was set up otherwise. Returns a session\_id; close\_session stops it.

*Hints: open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | `null` | An open\_source session, used instead of source. It has no audio |
| `source` | string | `null` | A file under the readable roots, or an http(s)/rtsp(s)/rtmp(s)/srt URL (HLS/DASH included). Give this or session\_id |
| `mode` | `"mjpeg"`, `"h264"` | `"mjpeg"` | h264 needs source and a current browser, and uses far less bandwidth |
| `quality` | integer, ≥ 10, ≤ 95 | `80` | JPEG quality |
| `max_dim` | integer, ≥ 64, ≤ 3840 | `1280` | Longest side of the picture; session\_id only |
| `port` | integer, ≥ 0, ≤ 65535 | `0` | 0 = any free port |

### `start_webrtc_server`

Show an open\_source session on a web page over WebRTC: less delay and far less bandwidth than start\_preview\_server, for several viewers. The page is reachable from this machine only, unless the server was set up otherwise. Returns a session\_id; close\_session stops it.

*Hints: open world.*

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `session_id` | string | required | From open\_source; its pictures are sent, without sound |
| `codec` | `"auto"`, `"vp8"`, `"h264"` | `"auto"` | auto lets browser and server agree |
| `size_reduction` | integer, ≥ 0, \< 90 | `0` | Make the picture smaller by this percentage |
| `ice_servers` | list of [IceServer](<#iceserver>), items ≤ 4 | `[]` | STUN/TURN servers, only needed for viewers outside this network. Everyone who opens the page gets to see them, password included |
| `port` | integer, ≥ 0, ≤ 65535 | `0` | 0 = any free port |

#### IceServer

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `url` | string, matching `^(stun\|turns?):[A-Za-z0-9][A-Za-z0-9.-]*(:\d{1,5})?(\?transport=(udp\|tcp))?$` | required | Such as stun:stun.example.com:3478 or turn:turn.example.com:3478 |
| `username` | string | `null` |  |
| `credential_ref` | string | `null` | Name of the password: X for FMM\_SECRET\_X |
