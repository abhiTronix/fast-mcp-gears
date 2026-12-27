# Contributing

## Set up

=== "uv"

    ```sh
    git clone https://github.com/abhiTronix/fast-mcp-gears.git
    cd fast-mcp-gears
    uv sync --extra live --group docs
    ```

=== "pip (25.1 or newer)"

    ```sh
    git clone https://github.com/abhiTronix/fast-mcp-gears.git
    cd fast-mcp-gears
    pip install -e ".[live]" --group dev --group docs
    ```

You need FFmpeg on `PATH`, as for using the server.

## Tests and lint

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
```

With pip, run the same commands without `uv run`.

The code follows PEP 8 with lines of up to 99 characters (72 for docstrings and comments); `ruff format` lays it out and `ruff check` enforces the rest.

Tests generate every media clip with FFmpeg's `lavfi` at session start; no media files are stored in git. To test with a new kind of clip, add it to `CLIPS` in `tests/conftest.py`.

Some tests skip on purpose:

- Screen and camera tests run only when a display or `/dev/video0` is present. On Linux without a display, run the suite under `xvfb-run -a`.
- The WebRTC and `NetGear_Async` tests run only with the `live` extra.
- `vidstab` tests run only with an FFmpeg built with libvidstab, and the `text` filter tests only with `drawtext`.
- `FMM_TEST_NETWORK=1` also runs a test against a public HLS stream.
- `FMM_TEST_MEDIAMTX=127.0.0.1` also broadcasts to a [MediaMTX](https://github.com/bluenviron/mediamtx) server on its default ports:

    ```sh
    docker run --rm -p 1935:1935 -p 8554:8554 -p 8890:8890/udp -e MTX_RTSPTRANSPORTS=tcp bluenviron/mediamtx
    ```

## Docs

The site is built with [Zensical](https://zensical.org) from `docs/` and `zensical.toml`. A push to `main` updates its `latest` version, a release adds one with its number, and a push to `dev` updates `dev`. [mike](https://github.com/squidfunk/mike) keeps all versions on the `gh-pages` branch, which GitHub Pages serves.

```sh
uv run --group docs zensical serve
uv run --group docs zensical build --strict
```

The first command shows a preview at `http://localhost:8000`; the second is what CI runs.

The tool catalog, the parameter tables on the tool pages, the prompt table and the README's table of tool groups are made from the server's own schemas. After changing a tool, its docstring or its parameters, run this on Linux and commit the files it changes:

```sh
uv run python docs/gen_tools.py
```

A test fails while a page is out of date. Text outside the generated part of a page is written by hand.

## Commits

New work goes to the `dev` branch and reaches `main` through a pull request. CI runs only on pull requests to `main`, so run the tests yourself before you push to `dev`.

One change per commit, with a message in the form `<gitmoji> type(scope): subject`, for example `🐛 fix(safety): refuse IPv6 site-local addresses`. Look at `git log` for more.

A change that users notice also gets a line in `CHANGELOG.md`, under `[Unreleased]`.

## Versions

`pyproject.toml`, `.claude-plugin/plugin.json`, the `plugin.json` in `.codex-plugin/`, `.cursor-plugin/` and `.plugin/` (VS Code and Copilot; two places each), `server.json` (three places) and the newest version in `CHANGELOG.md` carry the same version; a test compares them. Change them together and run `uv lock`. Plugin users get an update only when the version changes.

## Releases

1. On `dev`, set the version as above, turn `[Unreleased]` in `CHANGELOG.md` into that version with its date, and open a pull request to `main`.
2. When CI is green, merge it and publish a GitHub release with the tag `v<version>` on `main`.

That starts `.github/workflows/release.yml`: it runs the tests, uploads the package to PyPI, attaches the same files to the release, publishes the Docker image, then updates the entry in the [MCP registry](https://registry.modelcontextprotocol.io) from `server.json`. It stops if the tag and the version differ. A version on PyPI cannot be replaced, only followed by a new one.
