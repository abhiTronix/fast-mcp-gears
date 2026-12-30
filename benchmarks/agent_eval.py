"""Does an agent notice something short in a video? Runs Claude Code on
generated clips and counts how often it finds a card that is on screen
for a moment.

    python benchmarks/agent_eval.py 0.2.2 . .+skill --runs 10

Each setup is a version from PyPI, or `.` for this checkout; `+skill`
adds the watch-video skill of the same version. Needs a logged-in
`claude`, `uvx` and FFmpeg on PATH, and costs money: about $0.05 a run
with Sonnet. Prints a Markdown table; the logs stay in the folder it
names. A run counts as found only if the answer has the card's text.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent
SKILL = "skills/watch-video/SKILL.md"
PROMPT = "Watch media/clip.mp4 and tell me what happens in it."
CODE = "4711"
W, H, FPS, SLIDE = 1280, 720, 30, 8  # SLIDE: seconds per title
TITLES = {  # with background, BGR
    "Opening": (90, 20, 0),
    "Budget": (0, 80, 0),
    "Hiring": (90, 0, 90),
    "Roadmap": (110, 110, 0),
    "Risks": (30, 60, 100),
    "Questions": (90, 90, 90),
    "Closing": (0, 0, 0),
}


def picture(text: str, colour: tuple[int, int, int]) -> bytes:
    frame = np.full((H, W, 3), colour, np.uint8)
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 3, 5)
    at = ((W - w) // 2, (H + h) // 2)
    cv2.putText(frame, text, at, cv2.FONT_HERSHEY_DUPLEX, 3, (255, 255, 255), 5)
    return frame.tobytes()


def make_clip(path: Path, card_sec: float, seed: int) -> None:
    """56 s of title slides with a red card inside one of them. The seed
    sets where, so every setup gets the same clips.
    """
    rng = random.Random(seed)
    start = rng.randrange(len(TITLES)) * SLIDE + rng.uniform(1, SLIDE - 1 - card_sec)
    first, last = round(start * FPS), round((start + card_sec) * FPS)
    slides = [picture(*title) for title in TITLES.items()]
    card = picture(f"GATE CODE {CODE}", (0, 0, 200))
    cmd = f"ffmpeg -v error -f rawvideo -pix_fmt bgr24 -s {W}x{H} -r {FPS} -i - -c:v libx264"
    cmd += " -preset veryfast -pix_fmt yuv420p"
    with subprocess.Popen([*cmd.split(), str(path)], stdin=subprocess.PIPE) as p:
        for i in range(len(slides) * SLIDE * FPS):
            p.stdin.write(card if first <= i < last else slides[i // (SLIDE * FPS)])
    if p.returncode:
        raise SystemExit("FFmpeg could not write the clip.")


def run(folder: Path, clip: Path, setup: str, model: str) -> dict:
    version, _, skill = setup.partition("+")
    (folder / "media").mkdir(parents=True)
    shutil.copy(clip, folder / "media/clip.mp4")
    local = version == "."
    server = {
        "command": sys.executable if local else "uvx",
        "args": ["-m", "fast_mcp_gears"] if local else [f"fast-mcp-gears=={version}"],
        "env": {"FMM_ROOTS": str(folder), "FMM_OUTPUT_DIR": str(folder / "out")},
    }
    config = folder / "mcp.json"
    config.write_text(json.dumps({"mcpServers": {"gears": server}}))
    if skill:
        show = ["git", "-C", str(REPO), "show", f"v{version}:{SKILL}"]
        text = (REPO / SKILL).read_bytes() if local else subprocess.check_output(show)
        target = folder / ".claude" / SKILL
        target.parent.mkdir(parents=True)
        target.write_bytes(text)
    cmd = ["claude", "-p", PROMPT, "--model", model, "--output-format", "stream-json", "--verbose"]
    cmd += ["--setting-sources", "project", "--strict-mcp-config", "--mcp-config", str(config)]
    cmd += ["--no-session-persistence", "--permission-mode", "dontAsk", "--max-budget-usd", "1"]
    cmd += ["--tools", "Skill" if skill else "", "--allowedTools", "mcp__gears", "Skill"]
    env = os.environ | {"MCP_TIMEOUT": "60000"}
    start = time.monotonic()
    done = subprocess.run(
        cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=600
    )
    seconds = time.monotonic() - start
    (folder / "log.jsonl").write_bytes(done.stdout)
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith(b"{")]
    end = next((e for e in events if e.get("type") == "result"), {})
    if end.get("subtype") != "success":
        raise RuntimeError(f"{folder}: {end.get('subtype') or done.stderr.decode()[-500:]}")
    calls = [
        part["name"].removeprefix("mcp__gears__")
        for e in events
        if e.get("type") == "assistant"
        for part in e["message"]["content"]
        if part["type"] == "tool_use"
    ]
    return {
        "found": CODE in end["result"],
        "sec": seconds,
        "usd": end["total_cost_usd"],
        "calls": calls,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("setups", nargs="+", help="for example 0.2.2 or .+skill")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--card-sec", type=float, nargs="+", default=[1.2, 0.4])
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--parallel", type=int, default=6)
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="agent-eval-"))
    print(f"Logs: {root}\n", file=sys.stderr)

    with ThreadPoolExecutor(args.parallel) as pool:
        clips = {(c, n): root / f"{c}-{n}.mp4" for c in args.card_sec for n in range(args.runs)}
        list(pool.map(lambda item: make_clip(item[1], *item[0]), clips.items()))
        jobs = {
            (card, setup, n): pool.submit(
                run, root / f"{setup.replace('.', '_')}-{card}-{n}", clip, setup, args.model
            )
            for (card, n), clip in clips.items()
            for setup in args.setups
        }
    print("| Card on screen | Setup | Found | Mean time | Mean cost | Mean calls |")
    print("|---|---|---|---|---|---|")
    for card in args.card_sec:
        for setup in args.setups:
            results, failed = [], 0
            for n in range(args.runs):
                try:
                    results.append(jobs[card, setup, n].result())
                except (RuntimeError, subprocess.TimeoutExpired) as e:
                    failed += 1
                    print(e, file=sys.stderr)
            name = f"{setup.replace('.', '_')}-{card}.json"
            (root / name).write_text(json.dumps(results))
            if not results:
                continue
            sec, usd, calls = (
                statistics.mean(map(value, results))
                for value in (lambda r: r["sec"], lambda r: r["usd"], lambda r: len(r["calls"]))
            )
            found = f"{sum(r['found'] for r in results)} of {len(results)}"
            note = f" ({failed} failed)" if failed else ""
            row = [
                f"{card:g} s",
                setup,
                found + note,
                f"{sec:.0f} s",
                f"${usd:.2f}",
                f"{calls:.1f}",
            ]
            print("|", " | ".join(row), "|")


if __name__ == "__main__":
    main()
