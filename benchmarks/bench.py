"""Speed of the ways to move video through the server, and what its
images cost a model.

    python benchmarks/bench.py [seconds of 1080p video, default 30]

Needs only the installed package and FFmpeg. Prints Markdown tables;
every time is the median of 3 runs.
"""

from __future__ import annotations

import asyncio
import base64
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
from mcp import Client

SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 30
FPS = 30


def median(fn: Callable[[], object]) -> float:
    times = []
    for _ in range(3):
        start = time.perf_counter()
        fn()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def tokens(image: bytes) -> int:
    """Claude's count for an image it does not have to shrink: one token
    per started 28x28 block.
    """
    h, w = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR).shape[:2]
    return math.ceil(w / 28) * math.ceil(h / 28)


def transcoding(src: Path, out: Path) -> None:
    from fast_mcp_gears import tools

    codec = {"-vcodec": "libx264", "-preset": "veryfast", "-crf": 20}
    args = [str(x) for pair in codec.items() for x in pair]

    def one_process() -> None:
        cmd = ["-y", "-i", str(src), *args, "-pix_fmt", "yuv420p", str(out)]
        tools.run(cmd, lambda *_: None, threading.Event())

    def gears(frame_format: str, **extra: str) -> None:
        with tools.decoder(str(src), [], frame_format) as gear:
            tools.encode(
                str(out), tools.frames_of(gear), {**codec, "-input_framerate": FPS, **extra}
            )

    print(f"\n| Transcode {SECONDS} s of 1080p to H.264 | Frames per second |\n|---|---|")
    for name, fn in (
        ("One FFmpeg process", one_process),
        ("FFGear to WriteGear, YUV frames", lambda: gears("null", **{"-input_pixfmt": "yuv420p"})),
        ("FFGear to WriteGear, BGR frames", lambda: gears("bgr24", **{"-pix_fmt": "yuv420p"})),
    ):
        fps = SECONDS * FPS / median(fn)
        count = cv2.VideoCapture(str(out)).get(cv2.CAP_PROP_FRAME_COUNT)
        assert abs(count - SECONDS * FPS) <= 1, (name, count)
        print(f"| {name} | {fps:.0f} |")


async def pictures(src: Path) -> None:
    from fast_mcp_gears import server

    async with Client(server.build()) as c:

        async def ask(tool: str, **args: object) -> tuple[float, int, int]:
            """Seconds, images and image tokens of one call."""
            times = []
            for _ in range(3):
                start = time.perf_counter()
                r = await c.call_tool(tool, {"source": src.name, **args})
                times.append(time.perf_counter() - start)
                assert not r.is_error, r.content
            images = [base64.b64decode(b.data) for b in r.content if b.type == "image"]
            return statistics.median(times), len(images), sum(map(tokens, images))

        print("\n| First picture (`grab_frame`) | Seconds |\n|---|---|")
        for at in (0, SECONDS - 1):
            print(f"| At {at} s | {(await ask('grab_frame', at_sec=at))[0]:.2f} |")

        print("\n| `extract_frames` | Seconds | Images | Image tokens |\n|---|---|---|---|")
        for count in (4, 9, 16):
            for mode in ("contact_sheet", "images"):
                took, n, cost = await ask("extract_frames", count=count, return_as=mode)
                print(f"| {count} frames, `{mode}` | {took:.2f} | {n} | {cost} |")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ.update(FMM_ROOTS=tmp, FMM_TOOLSETS="frames")
        clip = root / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size=1920x1080:rate={FPS}:duration={SECONDS}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                str(clip),
            ],
            check=True,
        )
        print(f"Python {platform.python_version()}, {os.cpu_count()} CPU threads")
        transcoding(clip, root / "out.mp4")
        asyncio.run(pictures(clip))
