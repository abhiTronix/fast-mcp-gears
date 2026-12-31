"""Edit tools through the in-memory client; outputs checked with
Sourcer.
"""

from __future__ import annotations

import itertools
import os
import subprocess
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
import pytest
from deffcode import Sourcer

from fast_mcp_gears import config, encoders
from fast_mcp_gears.tools import edit
from tests.conftest import FFMPEG

pytestmark = pytest.mark.anyio


def probe(path: str) -> dict:
    return Sourcer(path, custom_ffmpeg=FFMPEG).probe_stream().retrieve_metadata()


def _lists(kind: str, name: str) -> bool:
    out = subprocess.run(
        [FFMPEG, "-hide_banner", f"-{kind}"], check=True, capture_output=True, text=True
    ).stdout
    return any(line.split()[1:2] == [name] for line in out.splitlines())


def generate(path: Path, *sources: str, options: tuple[str, ...] = ()) -> None:
    """Write a clip from lavfi sources."""
    inputs = [arg for s in sources for arg in ("-f", "lavfi", "-i", s)]
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", *inputs, *options, str(path)],
        check=True,
        stdin=subprocess.DEVNULL,
    )


async def made(client, tool: str, **args) -> dict:
    """Call an edit tool, check its result shape, return the probed
    output.
    """
    r = await client.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    assert (
        r.structured_content["status"] == "completed"
        and r.structured_content["session_id"] is None
    )
    f = r.structured_content["result"]
    assert Path(f["path"]).is_file() and f["size_bytes"] == Path(f["path"]).stat().st_size
    assert r.content[0].type == "resource_link" and r.content[0].uri == f["uri"]
    return f


async def test_trim_copy_and_accurate(client, clip):
    clip("basic.mp4")
    f = await made(client, "trim_video", source="basic.mp4", output="cut.mp4", start=0.5, end=1.5)
    assert f["uri"] == "fmm://outputs/cut.mp4" and f["mime_type"] == "video/mp4"
    m = probe(f["path"])
    assert m["source_has_audio"] and 0.9 <= m["source_duration_sec"] <= 1.6  # keyframe cut
    f = await made(
        client,
        "trim_video",
        source="basic.mp4",
        output="exact.mp4",
        start=0.5,
        end=1.5,
        accurate=True,
    )
    assert abs(probe(f["path"])["source_duration_sec"] - 1.0) < 0.1


async def test_trim_rejects_bad_range(client, clip):
    clip("basic.mp4")
    r = await client.call_tool(
        "trim_video", {"source": "basic.mp4", "output": "x.mp4", "start": 2, "end": 1}
    )
    assert r.is_error and "greater than start" in r.content[0].text


async def test_video_to_gif(client, clip):
    clip("basic.mp4")
    f = await made(
        client, "video_to_gif", source="basic.mp4", output="a.gif", end=1, fps=10, width=160
    )
    assert Path(f["path"]).read_bytes()[:6] == b"GIF89a"
    assert probe(f["path"])["source_video_resolution"] == [160, 120]


@pytest.mark.parametrize(
    "pattern", ["testsrc2", "smptebars", "mandelbrot", "life", "sierpinski", "gradients"]
)
async def test_generate_test_video(client, pattern):
    f = await made(
        client,
        "generate_test_video",
        output=f"{pattern}.mp4",
        pattern=pattern,
        duration=1,
        width=320,
        height=240,
        fps=15,
        with_audio=pattern == "testsrc2",
    )
    m = probe(f["path"])
    assert m["source_video_resolution"] == [320, 240] and m["source_video_framerate"] == 15.0
    assert m["source_has_audio"] == (pattern == "testsrc2")


async def test_extract_audio(client, clip):
    clip("basic.mp4")
    f = await made(client, "extract_audio", source="basic.mp4", output="a.m4a")
    m = probe(f["path"])
    assert m["source_has_audio"] and not m["source_has_video"]
    f = await made(client, "extract_audio", source="basic.mp4", output="a.wav", codec="wav")
    assert f["mime_type"] in ("audio/x-wav", "audio/wav", "audio/vnd.wave")


async def test_extract_audio_without_audio_fails_cleanly(client, clip, env):
    clip("vfr.mkv")  # video only
    r = await client.call_tool("extract_audio", {"source": "vfr.mkv", "output": "none.m4a"})
    assert r.is_error and "FFmpeg failed" in r.content[0].text
    assert not (config.settings().output_dir / "none.m4a").exists()  # no partial file left


async def test_replace_audio(client, clip):
    clip("vfr.mkv"), clip("basic.mp4")
    f = await made(
        client,
        "replace_audio",
        video="vfr.mkv",
        audio="basic.mp4",
        output="r.mp4",
        offset_sec=0.25,
    )
    m = probe(f["path"])
    assert m["source_has_video"] and m["source_has_audio"]


@pytest.fixture(scope="session")
def stills(media_root: Path) -> Path:
    folder = media_root / "stills"
    folder.mkdir(exist_ok=True)
    subprocess.run(
        [
            FFMPEG,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x120:rate=10,scale=161:121",
            "-frames:v",
            "10",
            str(folder / "img_%03d.png"),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    return folder


@pytest.mark.parametrize(
    "pattern",
    [
        "stills/img_%03d.png",
        pytest.param(
            "stills/*.png",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="FFmpeg for Windows has no glob support"
            ),
        ),
    ],
)
async def test_images_to_video_sequence(client, stills, pattern):
    f = await made(client, "images_to_video", pattern=pattern, output="seq.mp4", fps=10)
    m = probe(f["path"])
    assert m["source_video_resolution"] == [162, 122]  # odd size padded to even
    assert m["approx_video_nframes"] == 10


async def test_images_to_video_single_with_filters(client, stills):
    f = await made(
        client,
        "images_to_video",
        pattern="stills/img_001.png",
        output="still.mp4",
        fps=5,
        duration=2,
        filters=[{"op": "scale", "w": 80, "h": 60}, {"op": "grayscale"}],
    )
    m = probe(f["path"])
    assert m["source_video_resolution"] == [80, 60] and abs(m["source_duration_sec"] - 2) < 0.3


@pytest.mark.parametrize("pattern", ["../*.png", "*/img_%03d.png", "stills/none_*.png"])
async def test_images_to_video_rejects(client, stills, pattern):
    assert (
        await client.call_tool("images_to_video", {"pattern": pattern, "output": "x.mp4"})
    ).is_error


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
async def test_images_to_video_refuses_a_frame_linked_outside(client, media_root, tmp_path):
    folder = media_root / "linked"
    folder.mkdir()
    (tmp_path / "secret.png").write_bytes(b"x")
    (folder / "img_001.png").symlink_to(tmp_path / "secret.png")
    r = await client.call_tool(
        "images_to_video", {"pattern": "linked/img_%03d.png", "output": "x.mp4"}
    )
    assert r.is_error and "outside the readable roots" in r.content[0].text


async def test_overwrite_and_sandbox(client, clip):
    clip("basic.mp4")
    args = {"source": "basic.mp4", "output": "o.m4a"}
    await made(client, "extract_audio", **args)
    r = await client.call_tool("extract_audio", args)
    assert r.is_error and "overwrite" in r.content[0].text
    await made(client, "extract_audio", **args, overwrite=True)
    r = await client.call_tool("extract_audio", {"source": "basic.mp4", "output": "../escape.m4a"})
    assert r.is_error and "output directory" in r.content[0].text


async def test_failed_overwrite_keeps_the_old_file(client, clip):
    clip("vfr.mkv"), clip("basic.mp4")
    old = await made(client, "extract_audio", source="basic.mp4", output="keep.m4a")
    r = await client.call_tool(
        "extract_audio", {"source": "vfr.mkv", "output": "keep.m4a", "overwrite": True}
    )
    assert r.is_error
    assert Path(old["path"]).stat().st_size == old["size_bytes"]
    assert [p.name for p in Path(old["path"]).parent.iterdir()] == [
        "keep.m4a"
    ]  # no temporary file either


@pytest.mark.parametrize(
    ("args", "codec", "size"),
    [
        ({"output": "a.mp4"}, "h264", [320, 240]),
        (
            {
                "output": "a.mkv",
                "video_codec": "hevc",
                "crf": 30,
                "preset": "ultrafast",
                "audio": "copy",
            },
            "hevc",
            [320, 240],
        ),
        (
            {"output": "a.webm", "video_codec": "vp9", "bitrate": "300k", "audio": "opus"},
            "vp9",
            [320, 240],
        ),
        ({"output": "b.mkv", "video_codec": "av1", "audio": "drop"}, "av1", [320, 240]),
        ({"output": "c.mkv", "video_codec": "copy"}, "h264", [320, 240]),
        (
            {"output": "d.mp4", "filters": [{"op": "scale", "w": 161}, {"op": "fps", "fps": 10}]},
            "h264",
            [162, 120],
        ),
    ],
)
async def test_transcode(client, clip, args, codec, size):
    if codec == "av1" and not _lists("encoders", "libsvtav1"):
        pytest.skip("FFmpeg built without libsvtav1")
    clip("basic.mp4")
    f = await made(client, "transcode_video", source="basic.mp4", **args)
    m = probe(f["path"])
    # without a filter the decoder may be named (libdav1d, libvpx-vp9)
    # instead of the codec
    assert codec in str(m["source_video_decoder"]) and m["source_video_resolution"] == size
    assert (
        m["source_has_audio"] is (args.get("audio") != "drop")
        and abs(m["source_duration_sec"] - 2) < 0.2
    )


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"crf": 20, "bitrate": "1M"}, "not both"),
        ({"video_codec": "copy", "filters": [{"op": "hflip"}]}, "cannot be combined"),
        ({"video_codec": "vp9", "preset": "fast"}, "preset"),
        ({"video_codec": "vp9", "hw": "nvenc"}, "has no vp9 encoder"),
        ({"filters": [{"op": "trim", "end": 1}]}, "untrimmed"),
        ({"bitrate": "1M -f null"}, "bitrate"),
        ({"stream_index": 3}, "matches no streams"),
    ],
)
async def test_transcode_rejects(client, clip, args, message):
    clip("basic.mp4")
    r = await client.call_tool(
        "transcode_video", {"source": "basic.mp4", "output": "x.mp4", **args}
    )
    assert r.is_error and message in r.content[0].text


@pytest.mark.parametrize("hw", ["nvenc", "vaapi", "qsv"])
async def test_hardware_encoders_are_reported_as_they_behave(client, clip, hw):
    """Whatever this machine has: `ok` in system_info encodes; anything
    else is refused with the reason.
    """
    clip("basic.mp4")
    table = (await client.call_tool("system_info", {})).structured_content["video_encoders"]
    assert {state for codec, state in table["none"].items() if codec != "av1"} == {
        "ok"
    }  # not every build has av1
    for codec, state in table[hw].items():
        r = await client.call_tool(
            "transcode_video",
            {"source": "basic.mp4", "output": f"{codec}.mkv", "video_codec": codec, "hw": hw},
        )
        assert r.is_error is (state != "ok"), (codec, state, r.content[0].text)
        if r.is_error:
            assert (
                f"Cannot encode {codec} with hw={hw}" in r.content[0].text
                and "hw=none" in r.content[0].text
            )


def test_listed_encoder_that_fails_is_not_ok(monkeypatch):
    """FFmpeg lists it, but the test encode fails, as with a missing
    driver.
    """
    monkeypatch.setattr(encoders, "_supported", lambda _: ["h264_nvenc"])
    monkeypatch.setattr(encoders, "_working", set())
    monkeypatch.setattr(encoders, "options", lambda *_: ([], [], ["-c:v", "no_such_encoder"]))
    assert "does not work here" in encoders.problem(FFMPEG, "nvenc", "h264")


def sound(path: str, rate: int = 48000) -> np.ndarray:
    """The sound as mono samples from -1 to 1."""
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", path, "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    ).stdout
    return np.frombuffer(raw, np.float32)


def pitch(samples: np.ndarray, rate: int = 48000) -> float:
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return float(np.argmax(spectrum)) * rate / len(samples)


@pytest.mark.parametrize("speed", [0.25, 0.4, 0.5, 1.5, 2, 4])
async def test_transcode_speed(client, clip, speed):
    clip("basic.mp4")  # 60 frames, a 440 Hz tone
    f = await made(client, "transcode_video", source="basic.mp4", output="s.mp4", speed=speed)
    samples = sound(f["path"])
    assert len(decode(f["path"])) == 60 / speed
    assert abs(len(samples) / 48000 - 2 / speed) < 0.022  # one AAC frame
    assert abs(pitch(samples) - 440) < 5


async def test_transcode_speed_keeps_late_sound_and_picture_together(client, media_root):
    # white and a tone, both from 1 s on
    generate(
        media_root / "late_sound.mkv",
        "color=black:s=64x64:r=30:d=3",
        "sine=1000:d=2",
        options=(
            "-vf",
            "drawbox=t=fill:c=white:enable='gte(t,1)'",
            "-af",
            "volume=8,asetpts=PTS+1/TB",
        ),
    )
    for speed in (0.5, 2):
        f = await made(
            client,
            "transcode_video",
            source="late_sound.mkv",
            output=f"{speed}.mp4",
            speed=speed,
        )
        beep, flash = beep_and_flash(f["path"])
        assert abs(flash - 1 / speed) < 0.001 and abs(beep - flash) < 0.04


async def test_transcode_speed_with_other_options(client, clip):
    clip("basic.mp4")
    clip("black.mp4")
    f = await made(
        client,
        "transcode_video",
        source="basic.mp4",
        output="a.mp4",
        speed=2,
        audio="drop",
        filters=[{"op": "fps", "fps": 60}, {"op": "trim", "start": 0.5, "end": 1.5}],
    )
    assert len(decode(f["path"])) == 30 and not probe(f["path"])["source_has_audio"]
    f = await made(client, "transcode_video", source="black.mp4", output="b.mp4", speed=2)
    assert len(decode(f["path"])) == 30  # no sound to change
    for option in ("video_codec", "audio"):
        r = await client.call_tool(
            "transcode_video",
            {"source": "basic.mp4", "output": "c.mp4", "speed": 2, option: "copy"},
        )
        assert r.is_error and "re-encoding" in r.content[0].text


async def test_transcode_picks_stream(client, clip):
    clip("two_streams.mkv")
    files = [
        await made(
            client, "transcode_video", source="two_streams.mkv", output=f"{i}.mp4", stream_index=i
        )
        for i in (0, 1)
    ]
    a, b = (cv2.VideoCapture(f["path"]).read()[1] for f in files)
    assert cv2.absdiff(a, b).mean() > 20


def decode(path: str) -> list[np.ndarray]:
    cap, frames = cv2.VideoCapture(path), []
    while (frame := cap.read()[1]) is not None:
        frames.append(frame)
    return frames


@pytest.mark.skipif(not _lists("filters", "drawtext"), reason="FFmpeg built without drawtext")
async def test_transcode_text_time_place_and_color(client, clip):
    clip("black.mp4")  # its second second is black
    f = await made(
        client,
        "transcode_video",
        source="black.mp4",
        output="t.mp4",
        filters=[
            {
                "op": "text",
                "text": "Hi: 100%",
                "position": "bottom",
                "margin": 20,
                "color": "#FFFF00",
                "start": 1.2,
                "end": 1.5,
            }
        ],
    )
    black = np.array(decode(f["path"])[30:]).astype(int)
    yellow = (black[..., 0] < 100) & (black[..., 1] > 170) & (black[..., 2] > 170)  # BGR
    assert list(np.flatnonzero(yellow.any((1, 2)))) == list(range(6, 15))
    ys, xs = np.nonzero(yellow[10])
    assert abs((xs.min() + xs.max()) / 2 - 160) < 4 and 210 < ys.max() < 221


def shake(path: str) -> float:
    """Mean frame-to-frame camera movement in pixels, ignoring borders
    and steady motion.
    """
    grays = [
        cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)[40:-40, 40:-40].astype(np.float32)
        for f in decode(path)
    ]
    moves = [cv2.phaseCorrelate(a, b)[0] for a, b in itertools.pairwise(grays)]
    return float(np.median(np.abs(moves)))


VIDSTAB = pytest.param(
    "vidstab",
    marks=pytest.mark.skipif(
        not _lists("filters", "vidstabtransform"), reason="FFmpeg without libvidstab"
    ),
)


@pytest.mark.parametrize("mode", ["asw", "kalman", VIDSTAB])
async def test_stabilize_reduces_shake(client, clip, mode):
    before = shake(str(clip("shaky.mp4")))
    f = await made(client, "stabilize_video", source="shaky.mp4", output="s.mp4", mode=mode)
    assert shake(f["path"]) < 0.5 * before
    # asw never emits source frame 0
    assert len(decode(f["path"])) == (59 if mode == "asw" else 60)
    assert not probe(f["path"])["source_has_audio"]


def beep_and_flash(path: str) -> tuple[float, float]:
    """When the sound starts and when the picture turns white, in
    seconds.
    """
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        capture_output=True,
        check=True,
        stdin=subprocess.DEVNULL,
    ).stdout
    beep = int(np.argmax(np.abs(np.frombuffer(raw, np.int16).astype(int)) > 3000)) / 8000
    return beep, next(i for i, f in enumerate(decode(path)) if f.mean() > 200) / 30


@pytest.mark.parametrize("mode", ["asw", "kalman", VIDSTAB])
async def test_stabilize_keeps_audio_in_sync(client, media_root, mode):
    """A beep and a white flash both start at 1 s, and still coincide
    after stabilizing.
    """
    src = media_root / "sync.mp4"
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:duration=2",
            "-vf",
            "drawbox=t=fill:c=white:enable='gte(t,1)'",
            "-af",
            "volume=0:enable='lt(t,1)',volume=8",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    f = await made(
        client, "stabilize_video", source="sync.mp4", output="s.mp4", mode=mode, crop_n_zoom=True
    )
    beep, flash = beep_and_flash(f["path"])
    assert abs(beep - flash) < 0.04 and abs(flash - (29 if mode == "asw" else 30) / 30) < 0.001
    assert probe(f["path"])["source_video_resolution"] == [320, 240]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"border_type": "wrap"}, "only border_type=black"),
        ({"border_size": 4}, "no border_size"),
        ({"source": "http://1.1.1.1/a.mp4"}, "needs a file"),
        ({}, "built without libvidstab"),
    ],
)
async def test_vidstab_rejects(client, clip, monkeypatch, args, message):
    clip("shaky.mp4")
    if not args:
        monkeypatch.setattr(edit, "_capability", lambda *_: ())
    r = await client.call_tool(
        "stabilize_video", {"source": "shaky.mp4", "output": "s.mp4", "mode": "vidstab", **args}
    )
    assert r.is_error and message in r.content[0].text


def talk(path: Path, parts: list[tuple[float, int]], rate: str = "30") -> None:
    """A clip of (seconds, tone in Hz) parts. The picture is black where
    the tone is 0, light grey for 500 Hz and dark grey for others.
    """
    edges = list(itertools.accumulate((sec for sec, _ in parts), initial=0))
    level, tone = "16", "0"
    for (_, hz), end in zip(reversed(parts), reversed(edges[1:]), strict=True):
        level = f"if(lt(T,{end - 0.001:.3f}),{ {0: 16, 500: 200}.get(hz, 110) },{level})"
        tone = f"if(lt(t,{end:.3f}),{hz},{tone})"
    generate(
        path,
        f"color=black:s=64x64:r={rate}:d={edges[-1]},geq=lum='{level}':cb=128:cr=128",
        f"aevalsrc='0.4*sin(2*PI*t*({tone}))':s=48000:d={edges[-1]}",
        options=("-pix_fmt", "yuv420p", "-c:a", "aac"),
    )


@pytest.mark.parametrize("rate", ["30", "30000/1001"])
async def test_remove_silence(client, media_root, rate):
    """Silence at the start, in between and at the end goes, a short
    pause stays, and the picture still changes with the sound.
    """
    fps = float(Fraction(rate))
    parts = [(0.9, 0), (1.31, 500), (0.3, 0), (0.77, 1500), (1.27, 0), (1.13, 500)]
    parts += [(0.83, 0), (1.21, 1500), (1.4, 0)]
    talk(media_root / "talk.mp4", parts, rate)
    f = await made(client, "remove_silence", source="talk.mp4", output="r.mp4", keep_sec=0.1)
    levels = [frame.mean() for frame in decode(f["path"])]
    kinds = ["dark" if v < 50 else 500 if v > 160 else 1500 for v in levels]
    shown = [(kind, len(list(same)) / fps) for kind, same in itertools.groupby(kinds)]
    order = "dark 500 dark 1500 dark 500 dark 1500 dark"
    assert " ".join(str(kind) for kind, _ in shown) == order
    want = [0.1, 1.31, 0.3, 0.77, 0.2, 1.13, 0.2, 1.21, 0.1]
    assert all(abs(got - w) < 1.6 / fps for (_, got), w in zip(shown, want, strict=True))
    samples, at = sound(f["path"]), 0.0
    assert abs(len(samples) / 48000 - len(levels) / fps) < 0.03
    for kind, seconds in shown:
        middle = samples[int((at + 0.04) * 48000) : int((at + seconds - 0.04) * 48000)]
        if kind == "dark":
            assert len(middle) == 0 or np.abs(middle).max() < 0.05
        else:
            assert abs(pitch(middle) - kind) < 10 and np.abs(middle[:480]).max() > 0.2
        at += seconds


async def test_remove_silence_keeps_many_cuts_together(client, media_root):
    # 60 times: 0.63 s of 500 Hz, 0.61 s of silence, 0.67 s of 1500 Hz,
    # 0.57 s of silence
    generate(
        media_root / "many.mp4",
        "color=black:s=64x64:r=30000/1001:d=148.8,"
        "geq=lum='if(lt(mod(T,2.48),0.63),200,if(between(mod(T,2.48),1.24,1.91),110,16))'"
        ":cb=128:cr=128",
        "aevalsrc='0.4*sin(2*PI*t*if(lt(mod(t,2.48),0.63),500,if(between(mod(t,2.48),1.24,1.91),"
        "1500,0)))':s=48000:d=148.8",
        options=("-pix_fmt", "yuv420p", "-c:a", "aac"),
    )
    f = await made(client, "remove_silence", source="many.mp4", output="m.mp4", keep_sec=0)
    levels = np.array([frame.mean() for frame in decode(f["path"])])
    samples = sound(f["path"])
    starts = np.flatnonzero(np.diff((levels > 160).astype(int)) == 1) + 1
    assert len(starts) == 59
    for start in starts[-3:]:  # drift would be largest at the end
        at = int(start * 1001 / 30000 * 48000)
        assert abs(pitch(samples[at - 4400 : at - 2000]) - 1500) < 30
        assert abs(pitch(samples[at + 960 : at + 3360]) - 500) < 30


async def test_remove_silence_hears_a_room_as_silence(client, media_root):
    # the pause is not mute: it hums at -34 dB, as recorded rooms do
    hum = "aevalsrc='if(between(t,1,2),0.02,0.3)*sin(2*PI*440*t)':s=48000:d=3"
    generate(media_root / "room.mkv", "testsrc2=s=64x64:r=30:d=3", hum)
    f = await made(client, "remove_silence", source="room.mkv", output="r.mp4")
    assert abs(len(decode(f["path"])) - 66) <= 1
    args = {"source": "room.mkv", "output": "q.mp4", "threshold_db": -40}
    r = await client.call_tool("remove_silence", args)
    assert r.is_error and "No silence found" in r.content[0].text


async def test_remove_silence_when_sound_and_picture_differ_in_length(client, media_root):
    # 1 s without any sound, tone until 2 s, and 2 s without any sound
    late = ("-af", "asetpts=PTS+1/TB")
    generate(media_root / "late.mkv", "testsrc2=s=64x64:r=30:d=4", "sine=440:d=1", options=late)
    f = await made(client, "remove_silence", source="late.mkv", output="a.mp4", keep_sec=0)
    assert abs(len(decode(f["path"])) - 30) <= 1
    assert np.abs(sound(f["path"])[4800:43200]).reshape(-1, 480).max(axis=1).min() > 0.05
    # a picture of 1 s holds while the sound goes on
    tone = "aevalsrc='if(between(t,1,2),0,0.3*sin(2*PI*440*t))':s=48000:d=3"
    generate(media_root / "short.mkv", "testsrc2=s=64x64:r=30:d=1", tone)
    f = await made(client, "remove_silence", source="short.mkv", output="b.mp4", keep_sec=0)
    assert abs(len(decode(f["path"])) - 60) <= 1


@pytest.mark.parametrize(
    ("log", "keep", "parts"),
    [
        ("silence_start: 2\nsilence_end: 3 | silence_duration: 1", 0, [(0, 20), (30, 100)]),
        ("silence_start: 2\nsilence_end: 3", 0.2, [(0, 22), (28, 100)]),
        ("silence_start: -0.01\nsilence_end: 3", 0.2, [(28, 100)]),
        ("silence_start: 8", 0.2, [(0, 82)]),  # FFmpeg does not report the end
        ("silence_start: 8\nsilence_end: 10.02", 0.2, [(0, 82)]),
        ("silence_start: 0", 0.2, []),
        ("silence_start: 2.08333e-05\nsilence_end: 3", 0.2, [(28, 100)]),
        ("", 0.2, [(0, 100)]),
    ],
)
def test_loud_parts(log, keep, parts):
    lines = [f"[silencedetect @ 0x5581] [info] {line}" for line in log.splitlines()]
    log = "\n".join(["[info]     title : silence_start: 5", *lines])
    assert edit._loud_parts(log, 10, 100, keep) == parts


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"source": "tone.m4a"}, "no video stream"),
        ({"source": "gop.mp4"}, "has no sound"),
        ({}, "No silence found"),
        ({"source": "mute.mp4"}, "whole sound counts as silence"),
        ({"keep_sec": 0.25}, "less than half"),
        ({"source": "http://1.1.1.1/a.mp4"}, "needs a file"),
    ],
)
async def test_remove_silence_rejects(client, clip, media_root, args, message):
    clip("basic.mp4")
    clip("gop.mp4")
    generate(media_root / "tone.m4a", "sine=d=1")
    generate(media_root / "mute.mp4", "testsrc2=s=64x64:d=2", "anullsrc=d=2")
    r = await client.call_tool(
        "remove_silence", {"source": "basic.mp4", "output": "s.mp4", **args}
    )
    assert r.is_error and message in r.content[0].text
    assert not list(config.settings().output_dir.glob("*s.mp4"))


@pytest.mark.parametrize(
    ("layout", "n", "size", "duration"),
    [
        ("side_by_side", 2, [640, 240], 2),
        ("stack", 3, [320, 720], 2),
        ("grid", 3, [640, 480], 2),
        ("pip", 2, [320, 240], 2),
        ("cut", 3, [320, 240], 6),
        ("crossfade", 3, [320, 240], 5),
    ],
)
async def test_compose(client, clip, layout, n, size, duration):
    sources = ["basic.mp4", "black.mp4", "vfr.mkv"][:n]
    for s in sources:
        clip(s)
    f = await made(
        client,
        "compose_videos",
        sources=sources,
        output=f"{layout}.mp4",
        layout=layout,
        fade_sec=0.5,
    )
    m = probe(f["path"])
    assert m["source_video_resolution"] == size and abs(m["source_duration_sec"] - duration) < 0.15
    assert m["source_has_audio"]


async def test_compose_pip_position_and_margin(client, clip, media_root):
    clip("black.mp4")
    generate(media_root / "white.mp4", "color=white:s=64x48:r=30:d=2")
    f = await made(
        client,
        "compose_videos",
        sources=["black.mp4", "white.mp4"],
        output="p.mp4",
        layout="pip",
        position="bottom",
        margin=40,
        scale=0.25,
    )
    ys, xs = np.nonzero(decode(f["path"])[-1].min(axis=2) > 128)
    assert (xs.min(), xs.max() + 1, ys.min(), ys.max() + 1) == (120, 200, 140, 200)


async def test_compose_crossfade_blends_audio_and_fits_sizes(client, clip, media_root):
    clip("basic.mp4")
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-y",
            "-display_rotation",
            "90",
            "-i",
            str(media_root / "basic.mp4"),
            "-c",
            "copy",
            str(media_root / "portrait.mp4"),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    f = await made(
        client,
        "compose_videos",
        sources=["portrait.mp4", "basic.mp4"],
        output="x.mp4",
        layout="crossfade",
    )
    m = probe(f["path"])
    assert m["source_has_audio"] and abs(m["source_duration_sec"] - 3) < 0.15
    assert m["source_video_resolution"] == [
        240,
        320,
    ]  # the rotated first video decides, as it is displayed


@pytest.mark.parametrize(
    ("picture", "delay", "sound", "fade_sec", "seconds"),
    [
        (1, 0, 2.5, 0.5, 4.5),  # the sound goes on after the picture
        (1, 1.5, 2.5, 0.5, 4.5),  # the picture starts after the sound
        (2, 0, 2, 0.01, 4),  # a fade shorter than one frame
    ],
)
async def test_compose_crossfade_keeps_every_picture(
    client, media_root, picture, delay, sound, fade_sec, seconds
):
    for color in ("red", "blue"):
        subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color={color}:s=64x64:r=30:d={picture}",
                "-f",
                "lavfi",
                "-i",
                f"sine=440:d={sound}",
                "-vf",
                f"setpts=PTS+{delay}/TB",
                str(media_root / f"{color}.mkv"),
            ],
            check=True,
            stdin=subprocess.DEVNULL,
        )
    f = await made(
        client,
        "compose_videos",
        sources=["red.mkv", "blue.mkv"],
        output="x.mp4",
        layout="crossfade",
        fade_sec=fade_sec,
    )
    frames = decode(f["path"])
    assert abs(len(frames) - seconds * 30) <= 2
    blue = [frame[..., 0].mean() > frame[..., 2].mean() for frame in frames]  # BGR
    assert blue == sorted(blue) and abs(sum(blue) - len(blue) / 2) <= 2


@pytest.mark.parametrize("rate", ["30", "30000/1001"])
async def test_compose_cut_is_exact(client, media_root, rate):
    """Clips that do not end on a whole frame of the sound, of other
    sizes and rates: no frame lost, doubled or blended, and the sound
    changes with the picture.
    """
    fps = float(Fraction(rate))
    aac = ("-c:a", "aac")
    generate(media_root / "c0.mp4", f"color=red:s=64x64:r={rate}:d=1.5", "sine=500:d=1.5")
    generate(media_root / "c1.mp4", "color=blue:s=96x64:r=50:d=1.1", "sine=1500:d=1.1")
    generate(
        media_root / "c2.mkv", "color=lime:s=64x64:r=25:d=0.52", "sine=2500:d=0.7", options=aac
    )
    names = ["c0.mp4", "c1.mp4", "c2.mkv"] * 4
    f = await made(client, "compose_videos", sources=names, output="c.mp4", layout="cut")
    frames = [frame[24:40, 24:40].mean((0, 1)) for frame in decode(f["path"])]  # BGR
    clear = [(int(np.argmax(c)), sorted(c)[1] < 40) for c in frames]
    assert all(pure for _, pure in clear)
    shown = [(color, len(list(same))) for (color, _), same in itertools.groupby(clear)]
    lengths = [round(probe(str(media_root / n))["source_duration_sec"] * fps) for n in names]
    assert [color for color, _ in shown] == [2, 0, 1] * 4
    assert [count for _, count in shown] == lengths
    samples, at = sound(f["path"]), 0
    for (_, count), tone in zip(shown, [500, 1500, 2500] * 4, strict=True):
        begin, at = at, at + count
        for edge in (begin / fps + 0.03, at / fps - 0.08):
            part = samples[int(edge * 48000) :][:2400]
            assert abs(pitch(part) - tone) < 40, (begin, tone)


@pytest.mark.parametrize("layout", ["cut", "crossfade"])
async def test_compose_clip_without_sound_is_silent(client, clip, layout):
    clip("basic.mp4")
    clip("gop.mp4")  # no sound
    args = {
        "sources": ["basic.mp4", "gop.mp4", "basic.mp4"],
        "layout": layout,
        "fade_sec": 0.5,
    }
    f = await made(client, "compose_videos", output="a.mp4", **args)
    samples = sound(f["path"])[: 48000 * 5]
    tenths = np.abs(samples).reshape(-1, 4800).max(axis=1)
    quiet = slice(21, 39) if layout == "cut" else slice(21, 29)
    assert tenths[quiet].max() < 0.01
    assert tenths[:14].min() > 0.05 and tenths[quiet.stop + 7 :].min() > 0.05
    f = await made(client, "compose_videos", output="b.mp4", audio_from=None, **args)
    assert not probe(f["path"])["source_has_audio"]


async def test_compose_crossfade_keeps_late_sound_in_sync(client, media_root):
    src = str(media_root / "late.mkv")
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=64x64:r=30:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=440:d=1",
            "-af",
            "asetpts=PTS+1/TB",
            src,
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    f = await made(
        client,
        "compose_videos",
        sources=["late.mkv", "late.mkv"],
        output="x.mp4",
        layout="crossfade",
        fade_sec=0.5,
    )
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", f["path"], "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    ).stdout
    tenths = np.abs(np.frombuffer(raw, np.int16)[:28000].astype(int)).reshape(-1, 800).max(axis=1)
    # both clips: a second of silence, then a second of tone
    assert tenths[:9].max() < 100 and tenths[11:14].min() > 1000
    assert tenths[21:24].max() < 100 and tenths[26:34].min() > 1000


@pytest.mark.parametrize(
    "args",
    [
        {"layout": "pip", "sources": ["basic.mp4"] * 3},
        {"layout": "crossfade", "fade_sec": 5},
        {"audio_from": 2},
        {"sources": ["basic.mp4"]},
        {"layout": "side_by_side", "width": 3840, "sources": ["basic.mp4"] * 3},
    ],
)
async def test_compose_rejects(client, clip, args):
    clip("basic.mp4")
    args = {"layout": "grid", "sources": ["basic.mp4"] * 2, "output": "x.mp4", **args}
    assert (await client.call_tool("compose_videos", args)).is_error


async def test_watermark(client, clip, media_root):
    clip("basic.mp4")
    cv2.imwrite(
        str(media_root / "logo%d.png"), np.full((50, 100, 4), 255, np.uint8)
    )  # % must stay literal
    f = await made(
        client,
        "add_watermark",
        source="basic.mp4",
        image="logo%d.png",
        output="w.mp4",
        position="top_left",
        scale=0.25,
        opacity=1,
        margin=10,
    )
    frames = decode(f["path"])
    for frame in (frames[0], frames[-1]):
        assert frame[12:48, 12:88].min() > 220  # 80x40 white logo at 10,10, for the whole video
        assert frame[60:100, 100:200].mean() < 240
    assert len(frames) == 60 and probe(f["path"])["source_has_audio"]
    r = await client.call_tool(
        "add_watermark", {"source": "basic.mp4", "image": "../x.png", "output": "y.mp4"}
    )
    assert r.is_error


@pytest.mark.parametrize(
    ("fmt", "segment"), [("dash", "mpegts"), ("hls", "mpegts"), ("hls", "fmp4")]
)
async def test_package_adaptive_stream(client, clip, fmt, segment):
    clip("basic.mp4")
    r = await client.call_tool(
        "package_adaptive_stream",
        {
            "source": "basic.mp4",
            "output_dir": "pkg",
            "format": fmt,
            "segment_type": segment,
            "ladder": [{"resolution": "160x120", "video_bitrate": "200k"}],
        },
    )
    assert not r.is_error, r.content[0].text
    data = r.structured_content["result"]
    folder, manifest = Path(data["directory"]), Path(data["manifest"]["path"])
    assert data["variants"] == ["320x240", "160x120"] and data["files"] == len(
        list(folder.iterdir())
    )
    assert [p.name for p in folder.parent.iterdir()] == ["pkg"]  # temporary folder gone
    text = manifest.read_text()
    playlists = [p.read_text() for p in folder.iterdir() if p.suffix in (".mpd", ".m3u8")]
    assert not any(
        str(folder.parent) in p for p in playlists
    )  # relative, so the folder can be moved
    if fmt == "dash":
        ns = {"m": "urn:mpeg:dash:schema:mpd:2011"}
        video = ET.fromstring(text).findall(".//m:Representation[@width]", ns)
        assert [(v.get("width"), v.get("height")) for v in video] == [
            ("320", "240"),
            ("160", "120"),
        ]
    else:
        assert text.startswith("#EXTM3U") and text.count("#EXT-X-STREAM-INF") == 2
        assert all(
            (folder / line).is_file() for line in text.splitlines() if line and line[0] != "#"
        )
    if fmt == "hls" or _lists("demuxers", "dash"):  # a player can read it to the end
        out = subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-stats",
                "-i",
                str(manifest),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
        )
        assert out.returncode == 0 and "frame=   60" in out.stderr, out.stderr
    again = await client.call_tool(
        "package_adaptive_stream", {"source": "basic.mp4", "output_dir": "pkg"}
    )
    assert again.is_error and "directory" in again.content[0].text


async def test_package_rejects_urls(client):
    r = await client.call_tool(
        "package_adaptive_stream", {"source": "https://example.com/a.mp4", "output_dir": "p"}
    )
    assert r.is_error and "Only files" in r.content[0].text
