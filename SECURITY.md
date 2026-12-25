# Security

## Report a vulnerability

Please do not open a public issue. Use [Report a vulnerability](https://github.com/abhiTronix/fast-mcp-gears/security/advisories/new) on GitHub, which only the maintainers can read. If that page is not available, open an issue that asks for a private contact and says nothing about the problem itself.

Include the version or commit, the settings that matter (`FMM_*` names, without secret values), the tool call or request, and what it let you do.

Fixes go into the latest version only.

## What counts

[Safety](docs/safety.md) describes the limits the server keeps. A way around one of them is a vulnerability, for example:

- reading a file outside `FMM_ROOTS`, or writing outside `FMM_OUTPUT_DIR`
- reaching a private address without `FMM_ALLOW_PRIVATE_URLS`, or a device without `FMM_ALLOW_DEVICES`
- a secret or token that shows up in a result, an error or the log
- using the HTTP transport without its token, or another client's session

That page also names known limits, such as DNS rebinding, HTTP redirects and the `expert` tools not being a sandbox. Those are not new reports, but ideas for closing them are welcome.

Report a flaw in FFmpeg, OpenCV, VidGear or DeFFcode itself to that project. If this server makes it reachable, report it here too.
