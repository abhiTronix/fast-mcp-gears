"""Safety layer: path sandbox, URL policy (SSRF), filter compiler,
secret redaction.
"""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from vidgear.gears.helper import run_ffmpeg

from fast_mcp_gears import safety
from tests.conftest import FFMPEG

# ---------------------------------------------------------------- paths


@pytest.fixture
def sandbox(tmp_path: Path) -> tuple[Path, Path, Path]:
    root, out, outside = tmp_path / "root", tmp_path / "out", tmp_path / "outside"
    for d in (root, out, outside):
        d.mkdir()
    (root / "ok.mp4").write_bytes(b"x")
    (outside / "secret.txt").write_text("s")
    return root, out, outside


def test_input_path_inside_root(sandbox):
    root, _, _ = sandbox
    assert safety.input_path("ok.mp4", [root]) == root / "ok.mp4"
    assert safety.input_path(str(root / "ok.mp4"), [root]) == root / "ok.mp4"


@pytest.mark.parametrize(
    "path", ["../outside/secret.txt", "sub/../../outside/secret.txt", "/etc/passwd"]
)
def test_input_path_traversal_rejected(sandbox, path):
    root, _, _ = sandbox
    with pytest.raises(ToolError, match="outside the allowed roots"):
        safety.input_path(path, [root])


def test_input_path_missing(sandbox):
    with pytest.raises(ToolError, match="does not exist"):
        safety.input_path("nope.mp4", [sandbox[0]])


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlink_escape_rejected(sandbox):
    root, out, outside = sandbox
    (root / "link.txt").symlink_to(outside / "secret.txt")
    (root / "dirlink").symlink_to(outside)
    for p in ("link.txt", "dirlink/secret.txt"):
        with pytest.raises(ToolError, match="outside"):
            safety.input_path(p, [root])
    (out / "evil.mp4").symlink_to(outside / "secret.txt")
    with pytest.raises(ToolError, match="inside the output directory"):
        safety.output_path("evil.mp4", out, overwrite=True)


def test_output_path(sandbox):
    _, out, _ = sandbox
    target = safety.output_path("clips/a.mp4", out)
    assert target == out / "clips" / "a.mp4" and target.parent.is_dir()
    target.write_bytes(b"x")
    with pytest.raises(ToolError, match="overwrite=true"):
        safety.output_path("clips/a.mp4", out)
    assert safety.output_path("clips/a.mp4", out, overwrite=True) == target
    for bad in ("../x.mp4", "/tmp/x.mp4", ".", "clips"):
        with pytest.raises(ToolError):
            safety.output_path(bad, out, overwrite=True)


# ----------------------------------------------------------------- URLs


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "concat:http://example.com/a|http://example.com/b",
        "subfile,,start,0,end,0,,:http://example.com/x",
        "data:text/plain,hi",
        "hls+http://example.com/x.m3u8",
        "udp://8.8.8.8:1234",  # push only
        "gopher://example.com",
        "/local/path.mp4",
        "http://8.8.8.8/a b",
        "http://8.8.8.8/a\nHost: x",
    ],
)
def test_url_scheme_and_shape_rejected(url):
    with pytest.raises(ToolError):
        safety.check_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x",
        "http://localhost/x",
        "rtsp://10.0.0.5/cam",
        "rtmp://192.168.1.10/live",
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata
        "http://100.100.100.200/",  # CGNAT range (Alibaba metadata)
        "http://0.0.0.0/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",  # IPv4-mapped loopback
        "http://[fd00:ec2::254]/",  # AWS IPv6 metadata (ULA)
        "http://[64:ff9b::a00:1]/",  # 10.0.0.1 through a NAT64 gateway
        "http://[::127.0.0.1]/",  # IPv4-compatible loopback
        "http://[fec0::1]/",  # deprecated site-local
        "http://[::ffff:0:a00:1]/",  # 10.0.0.1 through SIIT
        "srt://224.0.0.1:9000",  # multicast
        "https://user:pw@127.0.0.1/",
    ],
)
def test_ssrf_ranges_rejected(url):
    with pytest.raises(ToolError, match=r"non-public|FMM_ALLOW_PRIVATE_URLS"):
        safety.check_url(url)
    assert safety.check_url(url, allow_private=True) == url


def test_public_urls_allowed():
    assert safety.check_url("https://8.8.8.8/stream.m3u8")
    assert safety.check_url("RTMPS://[2001:4860:4860::8888]:443/live/key")
    assert safety.check_url("udp://8.8.8.8:1234", push=True)


# -------------------------------------------------------------- sources


def test_check_source_file_and_url(sandbox):
    root, _, _ = sandbox
    assert safety.check_source("ok.mp4", [root]) == (
        str(root / "ok.mp4"),
        ["-protocol_whitelist", "file"],
    )
    url, opts = safety.check_source("rtsp://10.0.0.5/cam", [root], allow_private=True)
    assert url == "rtsp://10.0.0.5/cam" and opts == [
        "-protocol_whitelist",
        "rtsp,rtp,srtp,udp,tcp,tls",
    ]
    with pytest.raises(ToolError, match="not a file"):
        safety.check_source(".", [root])
    with pytest.raises(ToolError, match="non-public"):
        safety.check_source("http://127.0.0.1/x.m3u8", [root])


@pytest.mark.parametrize(
    "head",
    [
        b"#EXTM3U\nfile:///etc/passwd\n",
        b"\xef\xbb\xbf\n#EXTM3U\n",
        b"ffconcat version 1.0\n",
        b"ID3\x04\0\0\0\0\0\0#EXTM3U\n",  # FFmpeg skips an ID3 tag before probing
        b"<?xml version='1.0'?><MPD profiles='urn:mpeg:dash:profile:isoff-live:2011'/>",
        b"<!--"
        + b"x" * 5000
        + b"--><mpd profiles='urn:mpeg:DASH:profile:full:2011'>",  # found anywhere in 1 MiB
        b"<MPD profiles='urn:3GPP:PSS:profile:DASH10'>",
        b"\0" * 100 + b"<CompositionPlaylist><ContentTitle>x</ContentTitle>",
    ],
)
def test_local_playlists_rejected(sandbox, head):
    """A playlist or concat list under a root could name files outside
    it, whatever its extension.
    """
    root, _, _ = sandbox
    (root / "clip.mp4").write_bytes(head)
    with pytest.raises(ToolError, match="playlist"):
        safety.check_source("clip.mp4", [root])


def test_url_whitelist_plays_remote_hls_but_not_local_segments(tmp_path):
    """The http(s) whitelist from check_source keeps HLS over http
    working while a remote playlist cannot read local files. FFmpeg's
    own nested-open default agrees today; ours pins it per build.
    """
    import functools
    import http.server
    import threading

    seg = tmp_path / "seg.ts"
    subprocess.run(
        [
            FFMPEG,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(seg),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    for name, entry in (("ok.m3u8", "seg.ts"), ("evil.m3u8", f"file://{seg}")):
        (tmp_path / name).write_text(
            f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n{entry}\n#EXT-X-ENDLIST\n"
        )
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:

        def decode(playlist: str) -> int:
            url, opts = safety.check_source(f"{base}/{playlist}", [tmp_path], allow_private=True)
            return run_ffmpeg(
                [FFMPEG, "-hide_banner", *opts, "-i", url, "-f", "null", "-"], timeout=30
            ).returncode

        assert decode("ok.m3u8") == 0
        assert decode("evil.m3u8") != 0
    finally:
        httpd.shutdown()


# ----------------------------------------------------------- filter ops

ALL_OPS = [
    {"op": "scale", "w": 160},
    {"op": "crop", "w": 100, "h": 80, "x": 10, "y": 5},
    {"op": "crop", "w": 100, "h": 80},
    {"op": "rotate", "deg": 30},
    {"op": "transpose", "dir": "cclock"},
    {"op": "hflip"},
    {"op": "vflip"},
    {"op": "fps", "fps": 12.5},
    {"op": "trim", "start": 0.1, "end": 0.5},
    {"op": "reverse"},
    {"op": "eq", "brightness": 0.1, "contrast": 1.2, "saturation": 0.5},
    {"op": "grayscale"},
    {"op": "deinterlace"},
    {"op": "denoise", "strength": 6},
    {"op": "sharpen", "amount": -0.5},
    *({"op": "effect", "name": n} for n in safety.EFFECTS),
]


def _has_filter(name: str) -> bool:
    out = subprocess.run(
        [FFMPEG, "-hide_banner", "-filters"], check=False, capture_output=True, text=True
    ).stdout
    return any(line.split()[1:2] == [name] for line in out.splitlines())


def _render(vf: str) -> subprocess.CompletedProcess:
    """Run the chain on a 1 s lavfi clip; a broken or injected graph
    fails.
    """
    cmd = [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x240:rate=10:duration=1",
        "-vf",
        vf,
        "-f",
        "null",
        "-",
    ]
    return subprocess.run(
        cmd, check=False, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60
    )


@pytest.mark.parametrize(
    "op", ALL_OPS, ids=lambda o: o["op"] + ("-" + o["name"] if "name" in o else "")
)
def test_every_op_compiles_to_a_working_filter(op):
    vf = safety.compile_filters(safety.FilterOps.validate_python([op]))
    r = _render(vf)
    assert r.returncode == 0, f"{vf}: {r.stderr}"


def test_chain_compiles_in_order():
    ops = safety.FilterOps.validate_python(
        [{"op": "scale", "w": 640}, {"op": "hflip"}, {"op": "grayscale"}]
    )
    assert safety.compile_filters(ops) == "scale=w=640:h=-2,hflip,hue=s=0"
    assert safety.compile_filters([]) == ""


@pytest.mark.parametrize(
    "raw",
    [
        [{"op": "movie", "filename": "/etc/passwd"}],  # unknown op
        [{"op": "scale", "w": 100, "extra": "x"}],  # extra field
        [{"op": "scale", "w": "100,movie=/etc/passwd"}],  # not an int
        [{"op": "scale", "w": 100000}],  # out of range
        [{"op": "trim", "start": 5, "end": 2}],  # end before start
        [{"op": "effect", "name": "movie"}],  # enum
        [{"op": "text", "text": "a\nb"}],  # control chars
        [{"op": "text", "text": "a", "color": "red:x=1"}],
        [{"op": "text", "text": "a", "color": "#FF00"}],
        [{"op": "text", "text": "a", "position": "top", "y": 5}],
        [{"op": "text", "text": "a", "start": 4, "end": 4}],
    ],
)
def test_invalid_ops_rejected(raw):
    with pytest.raises(ValidationError):
        safety.FilterOps.validate_python(raw)


def test_escape_matches_ffmpeg_docs_example():
    # ffmpeg-filters "Notes on filtergraph escaping"
    text = "this is a 'string': may contain one, or more, special characters"
    assert safety.escape_filter_value(text) == (
        r"this is a \\\'string\\\'\\: may contain one\, or more\, special characters"
    )


@pytest.mark.skipif(not _has_filter("drawtext"), reason="FFmpeg built without drawtext")
def test_text_op_cannot_inject_filters():
    hostile = "x':text=y,movie=/etc/passwd[a];[a]null,%{pts}\\"
    vf = safety.compile_filters(
        safety.FilterOps.validate_python([{"op": "text", "text": hostile}])
    )
    r = _render(vf)
    assert r.returncode == 0, (
        f"{vf}: {r.stderr}"
    )  # a parsed `movie=` would fail on the missing input


@pytest.mark.parametrize(
    ("options", "drawn"),
    [
        ({}, "fontcolor=white:fontsize=24:x=10:y=10:text"),
        ({"y": 0}, "x=10:y=0:text"),
        ({"position": "bottom", "margin": 5}, "x=(w-tw)/2:y=h-th-5:text"),
        ({"position": "center"}, "x=(w-tw)/2:y=(h-th)/2:text"),
        ({"start": 6}, "enable='gte(t,5.999)':text"),
        ({"end": 10}, "enable='lt(t,9.999)':text"),
    ],
)
def test_text_op_placement_and_time(options, drawn):
    op = {"op": "text", "text": "a", **options}
    assert drawn in safety.compile_filters(safety.FilterOps.validate_python([op]))


# -------------------------------------------------------------- secrets


def test_stream_key_redacted_from_ffmpeg_stderr_tail():
    key = "sk_live_TOPSECRET42"
    cmd = [
        FFMPEG,
        "-hide_banner",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=duration=1",
        "-c:v",
        "libx264",
        "-f",
        "flv",
        f"rtmp://user:pass@127.0.0.1:1/live/{key}",
    ]
    tail = run_ffmpeg(cmd, timeout=30).stderr
    assert key in tail  # FFmpeg prints the output URL; otherwise this test proves nothing
    clean = safety.redact(tail, [key])
    assert key not in clean and "***" in clean and "user:pass" not in clean


def test_redact_variants_and_structures():
    key = "a/b c+d"
    text = f"raw {key} encoded {key.replace('/', '%2F').replace(' ', '%20').replace('+', '%2B')}"
    assert safety.redact(text, [key]) == "raw *** encoded ***"
    obj = {"content": [{"type": "text", "text": key}, {"type": "image", "data": key}], "n": 1}
    assert safety.redact_obj(obj, [key]) == {
        "content": [{"type": "text", "text": "***"}, {"type": "image", "data": key}],
        "n": 1,
    }


# --------------------------------------------------- raw FFmpeg options


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["-ss", "5", "-t", "2.5"],
        [
            "-vf",
            "scale=640:-2,drawbox=x=10:y=10,format=yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "23",
            "-an",
        ],
        [
            "-filter_complex",
            "[0:v]hflip[a];[a][1:v]overlay=x='if(gte(t,1),10,20)'[v]",
            "-map",
            "[v]",
            "-map",
            "-0:a",
        ],
        ["-af", "volumedetect", "-itsoffset", "-0.5"],
        ["-metadata", "title=A movie: the model", "-shortest"],
        ["-nostats", "-af", "astats=metadata=1", "-x265-params", "profile=main10:keyint=60"],
        ["-metadata", "filename=holiday.mp4", "-metadata:s:v", "model=iPhone 15", "-noshortest"],
    ],
)
def test_raw_options_allowed(args):
    assert safety.check_raw(args) == args


@pytest.mark.parametrize(
    "args",
    [
        ["out.mp4"],
        ["-an", "out.mp4"],
        ["-crf", "23", "out.mp4"],  # more outputs
        ["-metadata", "-vf", "out.mp4"],
        ["-f", "matroska", "-ss"],  # an option that swallows the next one
        ["-i", "x"],
        ["-I", "x"],
        ["-y"],
        ["-/vf", "x"],
        ["-", "x"],
        ["-attach", "x"],
        ["-progress", "x"],
        ["-protocol_whitelist", "file,http"],
        ["-dump_attachment:t", "x"],
        ["-passlogfile", "x"],
        ["-f", "concat"],
        ["-f", "tee"],
        ["-f", "Lavfi"],
        ["-f", "h\\ls"],
        ["-vf", "movie=x.mp4"],
        ["-vf", "null, mo\\vie = x.mp4"],
        ["-vf", "'amovie'=x"],
        ["-vf", "movie@a=x"],
        ["-vf", "drawtext=textfile=x"],
        ["-vf", "metadata=print:file=x"],
        ["-vf", "subtitles=x.srt"],
        ["-vf", "drawtext=text=/etc/passwd"],
        ["-x", "../x"],
        ["-x", "~/x"],
        ["-x", "C:\\x"],
        ["-x", "http://h/"],
        ["-x", "file:x"],
        ["-af", "azmq"],
        ["-filter:v", "frei0r=x"],
        ["-nostats", "x.mkv"],
        ["-pass", "1"],
        ["-stats_enc_pre:v", "x.txt"],
        ["-enable_drefs", "1"],  # write or read files
        ["-x264-params", "keyint=60:stats=x.log"],
        ["-x265-params", "csv=x.csv"],
        ["-x264opts", "pass=1"],
        ["-x264-params", "dump_yuv=d.yuv"],
        ["-formatprobesize", "5000000"],
        ["-vpre", "x"],
        ["-noshortest", "x.mp4"],
        ["-psnr", "x.mp4"],
    ],
)
def test_raw_options_refused(args):
    with pytest.raises(ToolError):
        safety.check_raw(args)


# ---------------------------------------------------------------- hosts


def test_known_host():
    for host in ("localhost:80", "127.0.0.1", "[::1]:8000", "192.168.1.5:1", socket.gethostname()):
        assert safety.known_host(host), host
    for host in ("", "evil.example", "localhost.evil.example:80", "[::1"):
        assert not safety.known_host(host), host
