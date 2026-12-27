"""Env-driven settings. Loaded once; FFmpeg is resolved and validated
here.
"""

from __future__ import annotations

import functools
import ipaddress
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from vidgear.gears.helper import get_valid_ffmpeg_path

TOOLSETS = ("inspect", "frames", "edit", "live", "serve", "network", "expert")
SECRET_PREFIX = "FMM_SECRET_"


@dataclass(frozen=True)
class Settings:
    roots: tuple[Path, ...]
    output_dir: Path
    ffmpeg: str
    toolsets: frozenset[str]
    allow_private_urls: bool
    allow_devices: bool
    bind_host: str
    max_sessions: int
    session_ttl: int
    max_sync_seconds: int
    max_jobs: int
    max_live_seconds: int
    http_port: int | None  # None = stdio
    http_tokens: tuple[str, ...] = field(
        repr=False
    )  # each one is a user with sessions of their own
    secrets: dict[str, str] = field(repr=False)  # never in logs or repr


def _flag(env: dict[str, str], name: str) -> bool:
    return env.get(name, "0").strip().lower() in ("1", "true", "yes", "on")


def _int(env: dict[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None
    if value < 1:
        raise ValueError(f"{name} must be >= 1, got {value}")
    return value


def _http(env: dict[str, str], host: str) -> tuple[int | None, tuple[str, ...]]:
    port = _int(env, "FMM_HTTP_PORT", 0) if env.get("FMM_HTTP_PORT", "").strip() else None
    if port and port > 65535:
        raise ValueError(f"FMM_HTTP_PORT must be <= 65535, got {port}")
    tokens = tuple(t.strip() for t in env.get("FMM_HTTP_TOKEN", "").split(",") if t.strip())
    if any(len(t) < 16 for t in tokens):
        raise ValueError(
            "FMM_HTTP_TOKEN needs at least 16 characters of random text, "
            "such as from: openssl rand -hex 32"
        )
    try:
        local = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if port and not tokens and not local:
        raise ValueError(
            f"FMM_HTTP_TOKEN is required to serve HTTP on {host}, which is not a loopback address"
        )
    return port, tokens


def resolve_ffmpeg(custom: str = "") -> str:
    """Absolute path of a working FFmpeg binary, or `RuntimeError` (fail
    fast).
    """
    candidate = custom or shutil.which("ffmpeg") or ""
    path = get_valid_ffmpeg_path(candidate, is_windows=os.name == "nt") if candidate else False
    if not path:
        raise RuntimeError(
            "No working FFmpeg found. Install FFmpeg on PATH or set FMM_FFMPEG to the ffmpeg "
            "binary "
            f"(tried {candidate or 'PATH'!r})."
        )
    return os.path.abspath(path)


def load(env: dict[str, str] | None = None) -> Settings:
    env = dict(os.environ if env is None else env)
    if _flag(env, "FMM_REQUIRE_ROOTS") and not env.get("FMM_ROOTS"):
        # the plugin manifests set this: some clients start the server
        # in the home folder
        raise ValueError(
            "Set the environment variable FMM_ROOTS to your media folder, then restart this app"
        )
    roots = tuple(
        Path(p.strip()).expanduser().resolve(strict=True)
        for p in (env.get("FMM_ROOTS") or os.getcwd()).split(os.pathsep)
        if p.strip()
    )
    if not roots:
        raise ValueError("FMM_ROOTS has no usable directory")
    output_dir = Path(env.get("FMM_OUTPUT_DIR") or roots[0] / "fmm-output").expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    toolsets = frozenset(
        t.strip() for t in env.get("FMM_TOOLSETS", "inspect,frames,edit").split(",") if t.strip()
    )
    if unknown := toolsets - set(TOOLSETS):
        raise ValueError(f"FMM_TOOLSETS has unknown groups {sorted(unknown)}; valid: {TOOLSETS}")
    if not _flag(env, "FMM_ALLOW_RAW_FFMPEG"):
        toolsets -= {"expert"}

    secrets = {
        k.removeprefix(SECRET_PREFIX): v
        for k, v in env.items()
        if k.startswith(SECRET_PREFIX) and v
    }
    if short := sorted(k for k, v in secrets.items() if len(v) < 8):
        # every copy of a secret in a result is replaced: a short one
        # would mangle paths and URLs too
        raise ValueError(
            f"{', '.join(SECRET_PREFIX + k for k in short)} must be at least 8 characters long"
        )
    bind_host = env.get("FMM_BIND_HOST", "127.0.0.1")
    http_port, http_tokens = _http(env, bind_host)

    return Settings(
        roots=roots,
        output_dir=output_dir,
        ffmpeg=resolve_ffmpeg(env.get("FMM_FFMPEG", "")),
        toolsets=toolsets,
        allow_private_urls=_flag(env, "FMM_ALLOW_PRIVATE_URLS"),
        allow_devices=_flag(env, "FMM_ALLOW_DEVICES"),
        bind_host=bind_host,
        max_sessions=_int(env, "FMM_MAX_SESSIONS", 8),
        session_ttl=_int(env, "FMM_SESSION_TTL", 600),
        max_sync_seconds=_int(env, "FMM_MAX_SYNC_SECONDS", 120),
        max_jobs=_int(env, "FMM_MAX_JOBS", max(1, (os.cpu_count() or 2) // 2)),
        max_live_seconds=_int(env, "FMM_MAX_LIVE_SECONDS", 7200),
        http_port=http_port,
        http_tokens=http_tokens,
        secrets=secrets,
    )


@functools.cache
def settings() -> Settings:
    """Process-wide settings from `os.environ`, loaded on first use."""
    return load()
