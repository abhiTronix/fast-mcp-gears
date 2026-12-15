"""Safety layer: path sandbox, URL policy, typed filter compiler, secret redaction.

Every check raises `ToolError`, so a rejected input reaches the model as `isError` with a short,
actionable message.
"""

from __future__ import annotations

import ipaddress
import math
import re
import socket
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote, urlsplit

from deffcode.utils import strip_url_credentials
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

# --------------------------------------------------------------------------- paths


def _anchor(path: str, base: Path) -> Path:
    p = Path(path).expanduser()
    return p if p.is_absolute() else base / p


def input_path(path: str, roots: Sequence[Path]) -> Path:
    """Resolve an existing file or directory under one of `roots`. Symlinks are followed first, so
    a link inside a root that points outside it is rejected. Relative paths start at the first root.
    """
    resolved = _anchor(path, roots[0]).resolve()
    if not any(resolved.is_relative_to(r) for r in roots):
        raise ToolError(f"Path {path!r} is outside the allowed roots (FMM_ROOTS).")
    if not resolved.exists():
        raise ToolError(f"Path {path!r} does not exist.")
    return resolved


def output_path(path: str, output_dir: Path, overwrite: bool = False) -> Path:
    """Resolve a writable file path under `output_dir` and create its parent directory.
    Relative paths start at `output_dir`. An existing target needs `overwrite=True`.
    """
    resolved = _anchor(path, output_dir).resolve()
    if resolved == output_dir or not resolved.is_relative_to(output_dir):
        raise ToolError(f"Output {path!r} must be a file inside the output directory {str(output_dir)!r}.")
    if resolved.is_dir():
        raise ToolError(f"Output {path!r} is a directory.")
    if resolved.exists() and not overwrite:
        raise ToolError(f"Output {path!r} already exists; pass overwrite=true to replace it.")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return resolved


# --------------------------------------------------------------------------- URLs

INPUT_SCHEMES = frozenset({"http", "https", "rtsp", "rtsps", "rtmp", "rtmps", "srt"})
PUSH_SCHEMES = frozenset({"rtmp", "rtmps", "rtsp", "rtsps", "srt", "udp"})


def _is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # `is_global` excludes private, loopback, link-local (incl. 169.254.169.254 metadata),
    # CGNAT/100.64.0.0/10, reserved and unspecified ranges.
    return ip.is_global and not ip.is_multicast


def check_url(url: str, allow_private: bool = False, push: bool = False) -> str:
    """Return `url` if its scheme is allowed and every address its host resolves to is public.
    Pseudo-protocols (`file:`, `concat:`, `subfile:`, `data:`, `hls+…`) fail the scheme allow-list.
    `push=True` checks a streaming destination: `udp` too, but no `http(s)`.
    """
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ToolError("URL must not contain whitespace or control characters.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as e:
        raise ToolError(f"Malformed URL: {e}.") from None
    scheme = parts.scheme.lower()
    allowed = PUSH_SCHEMES if push else INPUT_SCHEMES
    if scheme not in allowed:
        raise ToolError(f"URL scheme {scheme or '(none)'!r} is not allowed; use one of {sorted(allowed)}.")
    host = parts.hostname
    if not host:
        raise ToolError("URL has no host.")
    if allow_private:
        return url
    # ponytail: check-then-use; FFmpeg resolves the host again, so DNS rebinding can still swap in a
    # private address. Closing that needs pinning the resolved IP into the FFmpeg input (breaks TLS SNI).
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ToolError(f"Cannot resolve host {host!r}.") from None
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if not _is_public(ip):
            raise ToolError(
                f"Host {host!r} resolves to non-public address {ip}; "
                "set FMM_ALLOW_PRIVATE_URLS=1 to allow LAN/loopback sources."
            )
    return url


# --------------------------------------------------------------------------- sources

# Nested opens (HLS/DASH segments, RTSP data channels) inherit the input's protocol whitelist, so a
# remote playlist cannot pull in `file:` segments. FFmpeg 6.1's http protocol has a similar default;
# an explicit list pins it for every build and scheme.
# ponytail: segments on private addresses are not re-checked against the URL policy (SSRF via a
# public playlist); closing that needs a custom IO layer.
_HTTP = "http,https,tls,tcp,crypto"
_RTSP = "rtsp,rtp,srtp,udp,tcp,tls"
_RTMP = "rtmp,rtmps,tcp,tls"
_WHITELIST = {
    "http": _HTTP, "https": _HTTP, "rtsp": _RTSP, "rtsps": _RTSP, "rtmp": _RTMP, "rtmps": _RTMP, "srt": "srt,udp",
}
# Text formats FFmpeg demuxes by content that point at other files: HLS, ffconcat, DASH/XML.
_REFERENCE_MAGIC = (b"#EXTM3U", b"ffconcat", b"<?xml", b"<MPD")


def check_source(value: str, roots: Sequence[Path], allow_private: bool = False) -> tuple[str, list[str]]:
    """Validate a media source: an allowed URL, or a file under `roots`. Returns `(input, options)`;
    put `options` right before `-i input`. Local playlists/concat lists are refused, because their
    entries could name files outside the roots.
    """
    if "://" in value:
        url = check_url(value, allow_private)
        return url, ["-protocol_whitelist", _WHITELIST[urlsplit(url).scheme.lower()]]
    path = input_path(value, roots)
    if not path.is_file():
        raise ToolError(f"Source {value!r} is not a file.")
    with path.open("rb") as f:
        head = f.read(64).lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(_REFERENCE_MAGIC):
        raise ToolError(f"Source {value!r} is a playlist or concat list; pass a media file or URL instead.")
    return str(path), ["-protocol_whitelist", "file"]


# --------------------------------------------------------------------------- filter ops


def escape_filter_value(value: str) -> str:
    """Escape a string for use as one filter option value inside a `-vf` / `-filter_complex` graph:
    level 1 (option value: `\\ ' :`), then level 2 (graph description: `\\ ' [ ] , ;`).
    """
    value = re.sub(r"([\\':])", r"\\\1", value)
    return re.sub(r"([\\'\[\],;])", r"\\\1", value)


def _num(v: float) -> str:
    return format(v, ".6g")


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scale(_Op):
    """Resize. -1 keeps aspect, -2 keeps aspect rounded to an even size."""

    op: Literal["scale"]
    w: int = Field(-2, ge=-2, le=8192)
    h: int = Field(-2, ge=-2, le=8192)

    def compile(self) -> str:
        return f"scale=w={self.w}:h={self.h}"


class Crop(_Op):
    """Crop to w x h at x,y (default: centred)."""

    op: Literal["crop"]
    w: int = Field(ge=1, le=8192)
    h: int = Field(ge=1, le=8192)
    x: int | None = Field(None, ge=0, le=8192)
    y: int | None = Field(None, ge=0, le=8192)

    def compile(self) -> str:
        args = {"w": self.w, "h": self.h, "x": self.x, "y": self.y}
        return "crop=" + ":".join(f"{k}={v}" for k, v in args.items() if v is not None)


class Rotate(_Op):
    """Rotate by any angle (frame size kept, corners filled black). Prefer `transpose` for 90° turns."""

    op: Literal["rotate"]
    deg: float = Field(ge=-360, le=360)

    def compile(self) -> str:
        return f"rotate=a={_num(math.radians(self.deg))}"


class Transpose(_Op):
    op: Literal["transpose"]
    dir: Literal["clock", "cclock", "clock_flip", "cclock_flip"] = "clock"

    def compile(self) -> str:
        return f"transpose=dir={self.dir}"


class HFlip(_Op):
    op: Literal["hflip"]

    def compile(self) -> str:
        return "hflip"


class VFlip(_Op):
    op: Literal["vflip"]

    def compile(self) -> str:
        return "vflip"


class Fps(_Op):
    op: Literal["fps"]
    fps: float = Field(gt=0, le=240)

    def compile(self) -> str:
        return f"fps=fps={_num(self.fps)}"


class Trim(_Op):
    """Keep [start, end) seconds of video and reset timestamps. Audio is not trimmed by this op."""

    op: Literal["trim"]
    start: float = Field(0, ge=0)
    end: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def _order(self) -> Trim:
        if self.end is not None and self.end <= self.start:
            raise ValueError("trim end must be greater than start")
        return self

    def compile(self) -> str:
        end = f":end={_num(self.end)}" if self.end is not None else ""
        return f"trim=start={_num(self.start)}{end},setpts=PTS-STARTPTS"


class Reverse(_Op):
    """Play backwards. Buffers every frame in memory: trim long inputs first."""

    op: Literal["reverse"]

    def compile(self) -> str:
        return "reverse"


class Eq(_Op):
    op: Literal["eq"]
    brightness: float = Field(0.0, ge=-1, le=1)
    contrast: float = Field(1.0, ge=-1000, le=1000)
    saturation: float = Field(1.0, ge=0, le=3)

    def compile(self) -> str:
        return (
            f"eq=brightness={_num(self.brightness)}:contrast={_num(self.contrast)}"
            f":saturation={_num(self.saturation)}"
        )


class Grayscale(_Op):
    op: Literal["grayscale"]

    def compile(self) -> str:
        return "hue=s=0"  # stays YUV, so every encoder accepts it


class Deinterlace(_Op):
    op: Literal["deinterlace"]

    def compile(self) -> str:
        return "bwdif=mode=send_frame"


class Denoise(_Op):
    op: Literal["denoise"]
    strength: float = Field(4.0, ge=0, le=30)

    def compile(self) -> str:
        return f"hqdn3d=luma_spatial={_num(self.strength)}"


class Sharpen(_Op):
    """amount > 0 sharpens, < 0 blurs."""

    op: Literal["sharpen"]
    amount: float = Field(1.0, ge=-2, le=5)

    def compile(self) -> str:
        return f"unsharp=luma_msize_x=5:luma_msize_y=5:luma_amount={_num(self.amount)}"


class Text(_Op):
    """Draw text (needs an FFmpeg built with libfreetype: see `list_ffmpeg_capabilities`)."""

    op: Literal["text"]
    text: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f\x7f]*$")
    x: int = Field(10, ge=0, le=8192)
    y: int = Field(10, ge=0, le=8192)
    size: int = Field(24, ge=8, le=256)

    def compile(self) -> str:
        # expansion=none: no %{...} sequences, so the text is printed literally
        return (
            f"drawtext=expansion=none:fontcolor=white:fontsize={self.size}:x={self.x}:y={self.y}"
            f":text={escape_filter_value(self.text)}"
        )


EFFECTS = {
    "jetcolor": "pseudocolor=preset=turbo",
    "ghosting": "lagfun=decay=0.95",
    "pixelate": "pixelize=w=16:h=16",
    "bitplane": "lutyuv=y='bitand(val,128)':u=128:v=128",
    "vectorscope": "vectorscope",
}


class Effect(_Op):
    op: Literal["effect"]
    name: Literal["jetcolor", "ghosting", "pixelate", "bitplane", "vectorscope"]

    def compile(self) -> str:
        return EFFECTS[self.name]


FilterOp = Annotated[
    Scale | Crop | Rotate | Transpose | HFlip | VFlip | Fps | Trim | Reverse | Eq | Grayscale
    | Deinterlace | Denoise | Sharpen | Text | Effect,
    Field(discriminator="op"),
]
FilterOps = TypeAdapter(list[FilterOp])


def compile_filters(ops: Iterable[FilterOp]) -> str:
    """Compile validated ops into one `-vf` chain ("" for no ops)."""
    return ",".join(op.compile() for op in ops)


# --------------------------------------------------------------------------- secrets

_BINARY_KEYS = frozenset({"data", "blob"})  # base64 payloads of image/audio/resource content


def redact(text: str, secrets: Iterable[str]) -> str:
    """Replace each secret (raw and URL-encoded) with `***` and strip `user:pass@` from URLs."""
    variants = {v for s in secrets if s for v in (s, quote(s, safe=""))}
    for value in sorted(variants, key=len, reverse=True):
        text = text.replace(value, "***")
    return strip_url_credentials(text)


def redact_obj(obj: Any, secrets: Sequence[str]) -> Any:
    """`redact` every string in a JSON-like structure, skipping base64 `data`/`blob` payloads."""
    if isinstance(obj, str):
        return redact(obj, secrets)
    if isinstance(obj, list):
        return [redact_obj(v, secrets) for v in obj]
    if isinstance(obj, dict):
        return {k: v if k in _BINARY_KEYS else redact_obj(v, secrets) for k, v in obj.items()}
    return obj
