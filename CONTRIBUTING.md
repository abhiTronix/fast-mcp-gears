# Contributing

Bug reports, ideas and pull requests are welcome. Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

- **Bugs and ideas:** [open an issue](https://github.com/abhiTronix/fast-mcp-gears/issues/new/choose). Check [Troubleshooting](docs/troubleshooting.md) first.
- **Security problems:** do not open an issue; see [SECURITY.md](SECURITY.md).
- **Code and docs:** the [contributing guide](docs/contributing.md) covers the setup, the tests and which of them skip on purpose, adding a test clip, the generated tool reference and the commit style. For a larger change, open an issue first so we can agree on it.

Before you open a pull request:

```sh
uv run ruff check
uv run ruff format --check
uv run pytest
```
