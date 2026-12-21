"""Which video encoders `transcode_video` offers, their options, and
whether they work on this machine.
"""

from __future__ import annotations

import concurrent.futures
import functools
import subprocess
from pathlib import Path

from vidgear.gears.helper import get_supported_vencoders

ENCODERS = {
    "none": {"h264": "libx264", "hevc": "libx265", "av1": "libsvtav1", "vp9": "libvpx-vp9"},
    "nvenc": {"h264": "h264_nvenc", "hevc": "hevc_nvenc", "av1": "av1_nvenc"},
    "vaapi": {"h264": "h264_vaapi", "hevc": "hevc_vaapi", "av1": "av1_vaapi", "vp9": "vp9_vaapi"},
    "qsv": {"h264": "h264_qsv", "hevc": "hevc_qsv", "av1": "av1_qsv", "vp9": "vp9_qsv"},
}
_CRF = {"h264": 20, "hevc": 24, "av1": 30, "vp9": 32}
_supported = functools.cache(get_supported_vencoders)


def options(
    codec: str,
    hw: str = "none",
    crf: int | None = None,
    bitrate: str | None = None,
    preset: str | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """`(options before -i, extra filters, encoder options)`. Frames
    stay in system memory between decoder, filters and encoder, so every
    typed filter works with every `hw`.
    """
    q = str(_CRF[codec] if crf is None else crf)
    name = ["-c:v", ENCODERS[hw][codec]]
    if hw == "nvenc":
        rate = ["-b:v", bitrate] if bitrate else ["-cq", q, "-b:v", "0"]
        # decode there too; FFmpeg falls back to the CPU for what the
        # GPU cannot decode
        return ["-hwaccel", "cuda"], [], [*name, *rate, "-pix_fmt", "yuv420p"]
    if hw == "vaapi":
        # without a node FFmpeg is left to fail on the default path,
        # with a clear message
        node = next(iter(sorted(Path("/dev/dri").glob("renderD*"))), "/dev/dri/renderD128")
        rate = ["-b:v", bitrate] if bitrate else ["-qp", q]
        return ["-vaapi_device", str(node)], ["format=nv12", "hwupload"], [*name, *rate]
    if hw == "qsv":
        rate = ["-b:v", bitrate] if bitrate else ["-global_quality", q]
        return [], ["format=nv12"], [*name, *rate]
    speed = {
        "h264": ["-preset", preset or "veryfast"],
        "hevc": ["-preset", preset or "veryfast"],
        "av1": ["-preset", "8"],
        "vp9": ["-deadline", "good", "-cpu-used", "4", "-row-mt", "1"],
    }[codec]
    rate = (
        ["-b:v", bitrate] if bitrate else ["-crf", q, *(["-b:v", "0"] if codec == "vp9" else [])]
    )
    return [], [], [*name, *speed, *rate, "-pix_fmt", "yuv420p"]


_working: set[tuple[str, str, str]] = set()


def problem(ffmpeg: str, hw: str, codec: str) -> str | None:
    """Why this encoder cannot be used here, or None if it works. An
    encoder listed by FFmpeg can still lack its driver or a GPU that
    supports it, so hardware ones encode a few test frames. Only
    successes are remembered: a busy GPU or a driver installed later
    must not look broken.
    """
    name = ENCODERS[hw].get(codec)
    if name is None:
        return f"hw={hw} has no {codec} encoder"
    if name not in _supported(ffmpeg):
        return f"this FFmpeg build has no {name} encoder"
    if hw == "none" or (ffmpeg, hw, codec) in _working:
        return None
    pre, filters, encoder = options(codec, hw)
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        *pre,
        "-f",
        "lavfi",
        "-i",
        "color=size=320x240:rate=10:duration=0.5",
        *(["-vf", ",".join(filters)] if filters else []),
        *encoder,
        "-f",
        "null",
        "-",
    ]
    try:
        run = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return f"{name} did not finish a test encode (driver hangs?)"
    if run.returncode != 0:
        cause = next(
            (line.strip() for line in run.stderr.splitlines() if line.strip()),
            f"exit {run.returncode}",
        )
        return (
            f"{name} is in this FFmpeg build but does not work here (driver or GPU): {cause[:200]}"
        )
    _working.add((ffmpeg, hw, codec))
    return None


def status(ffmpeg: str) -> dict[str, dict[str, str]]:
    """`{hw: {codec: "ok" or the reason it cannot be used}}` for
    everything transcode_video offers.
    """
    pairs = [(hw, codec) for hw, codecs in ENCODERS.items() for codec in codecs]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        found = pool.map(lambda p: problem(ffmpeg, *p) or "ok", pairs)
        table: dict[str, dict[str, str]] = {hw: {} for hw in ENCODERS}
        for (hw, codec), state in zip(pairs, found, strict=True):
            table[hw][codec] = state
    return table
