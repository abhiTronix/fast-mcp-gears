# Install FFmpeg

The tools run on FFmpeg **5.1 or newer**. The server takes the `ffmpeg` on `PATH`, or the one [`FMM_FFMPEG`](#use-a-specific-ffmpeg) names, and does not start without one. The [Docker image](docker.md) brings its own.

=== "Linux"

    | Distribution | Command |
    |---|---|
    | Debian 12 or newer, Ubuntu 24.04 or newer | `sudo apt install ffmpeg` |
    | Arch Linux | `sudo pacman -S ffmpeg` |
    | Fedora | Turn on [RPM Fusion](https://rpmfusion.org/Configuration), then `sudo dnf install ffmpeg --allowerasing` |

    Ubuntu 22.04 has FFmpeg 4.4, which is too old. Fedora's own `ffmpeg-free` has no `libx264`, the H.264 encoder many tools use. Take a [ready-made build](#use-a-specific-ffmpeg) or the Docker image instead.

=== "macOS"

    With [Homebrew](https://brew.sh):

    ```sh
    brew install ffmpeg
    ```

    This build has no libvidstab and no libfreetype, so `stabilize_video` with `mode="vidstab"` and the `text` filter do not work. `ffmpeg-full` has both, but Homebrew does not put it on `PATH`. Install it and set `FMM_FFMPEG` to the path the second command prints:

    ```sh
    brew install ffmpeg-full
    echo "$(brew --prefix ffmpeg-full)/bin/ffmpeg"
    ```

=== "Windows"

    With one of these package managers. WinGet's build can encode AV1 on the CPU; Chocolatey's cannot, because it has no `libsvtav1`.

    === "WinGet (recommended)"

        ```powershell
        winget install Gyan.FFmpeg
        ```

    === "Chocolatey"

        ```powershell
        choco install ffmpeg
        ```

    === "Scoop"

        ```powershell
        scoop install ffmpeg
        ```

    Then open a new terminal and restart your MCP client, so that they see the new `PATH`.

## Check it

```sh
ffmpeg -version
```

The first line shows the version. Once the server runs, ask your agent to *"run system_info"*: it reports the FFmpeg in use and the encoders that work. `list_ffmpeg_capabilities` shows which filters and codecs your build has; [some tools need a library](../troubleshooting.md#ffmpeg-builds) that not every build includes.

## Use a specific FFmpeg

Set `FMM_FFMPEG` to the binary, or to the folder that holds it:

```json
"env": {
  "FMM_ROOTS": "/path/to/media",
  "FMM_FFMPEG": "/path/to/ffmpeg/bin/ffmpeg"
}
```

Do this when:

- **Your distribution's FFmpeg is too old or lacks a library.** Download a ready-made build: [BtbN's builds](https://github.com/BtbN/FFmpeg-Builds/releases) for Linux and Windows (take a `gpl` one), or another from [ffmpeg.org](https://ffmpeg.org/download.html).
- **FFmpeg works in your terminal, but the server reports `No working FFmpeg found`.** A desktop app may not see your shell's `PATH`, which is common on macOS. `which ffmpeg` prints the path to use, on Windows `where.exe ffmpeg`.
