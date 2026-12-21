# Privacy

fast-mcp-gears runs on your own machine. Its authors run no service for it, and it has no telemetry, analytics, accounts or update checks: nothing about you, your media or your use of it is sent to them.

## What it reads and keeps

- **Media:** files in the folders you allow with `FMM_ROOTS`, and the URLs a tool is asked to open. Camera, screen and microphone stay off unless you set `FMM_ALLOW_DEVICES=1`.
- **Files:** results go to your output folder and stay there until you delete them. The optional `network` group keeps its keys and sockets in `~/.fast-mcp-gears`.
- **Memory only:** jobs, sessions and their pictures. They are gone when the server stops.

## Where data goes

- **Your MCP client:** it gets every tool result, which includes pictures from your videos, file names and metadata. The client normally passes these on to its model provider, whose privacy policy then applies.
- **Addresses you or the model choose:** the server connects to the URLs it is given as sources, and the broadcast, NetGear and WebRTC tools send pictures (some also sound) to the destinations or viewers they are given. The STUN and TURN servers you name for WebRTC see the network addresses of both sides.
- **Package downloads:** installing the package, the plugin or the Docker image contacts their hosts, such as PyPI. The Claude Code plugin does this on its first start and after updates.

Stream keys and passwords set as `FMM_SECRET_<NAME>` are replaced with `***` in everything the server returns and logs.

## Questions

Open an issue at https://github.com/abhiTronix/fast-mcp-gears/issues. Issues are public, so leave private details out.
