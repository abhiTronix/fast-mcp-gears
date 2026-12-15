"""Local web servers (group `serve`): play a DASH/HLS folder, preview a live source in a browser."""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import secrets
import socket
import tempfile
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any, Literal
from urllib.parse import quote, urlsplit

import uvicorn
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ToolAnnotations
from pydantic import BaseModel, Field
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from vidgear.gears.asyncio import WebGear
from vidgear.gears.helper import Backend

from .. import jobs, media
from ..config import settings
from ..jobs import JobStatus
from .live import Feed, SessionId, Source, live_source, one_of

Port = Annotated[int, Field(ge=0, le=65535, description="0 = any free port")]
MAX_VIEWERS = 16


def _known_host(host: str) -> bool:
    """An address, localhost or this machine's name. A web page that points its own domain at this
    server (DNS rebinding) is refused.
    """
    try:
        name = urlsplit(f"//{host}").hostname or ""
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return name in ("localhost", socket.gethostname().lower())


class _Guard:
    """Refuses other sites' pages, marks the session as used, and keeps players from caching playlists."""

    def __init__(self, app: Any, touch: Callable[[], None]):
        self.app, self.touch = app, touch

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        host, origin = headers.get("host", ""), headers.get("origin")
        # browsers let any page open a WebSocket, so its origin must be our own page
        foreign = scope["type"] == "websocket" and origin and urlsplit(origin).netloc != host
        if foreign or not _known_host(host):
            return await PlainTextResponse("Forbidden", 403)(scope, receive, send)

        async def used(message: Any) -> None:
            self.touch()
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", ()), (b"cache-control", b"no-cache")]
            await send(message)

        await self.app(scope, receive, used)


def _listen(port: int) -> tuple[socket.socket, str]:
    """A listening socket on FMM_BIND_HOST and the base URL to reach it."""
    host = settings().bind_host
    try:
        family, _, _, _, address = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0]
        sock = socket.create_server(address[:2], family=family)
    except OSError as e:
        raise ToolError(f"Cannot listen on {host}:{port}: {e}.") from None
    if ipaddress.ip_address(address[0]).is_unspecified:
        host = socket.gethostname()
    return sock, f"http://{f'[{host}]' if ':' in host else host}:{sock.getsockname()[1]}"


def _run(
    job: jobs.Job, app: Any, sock: socket.socket, data: BaseModel, stop: Callable[[], None] = lambda: None
) -> None:
    """Serve until the session is closed."""
    server = uvicorn.Server(uvicorn.Config(
        _Guard(app, job.touch), log_config=None, log_level="error", access_log=False, lifespan="on",
        limit_concurrency=MAX_VIEWERS * 2, timeout_graceful_shutdown=2, ws="websockets-sansio"))

    def on_stop() -> None:
        server.should_exit = True
        stop()

    job.on_stop = on_stop
    if job.cancel.is_set():
        return on_stop()
    job.publish(data)  # the socket already listens: early requests wait in its queue
    asyncio.run(server.serve(sockets=[sock]))
    if not job.cancel.is_set():
        raise ToolError("The web server stopped by itself.")


class Served(BaseModel):
    url: str = Field(description="Base URL of the folder; files are below it by name")
    manifests: list[str] = Field(description="URLs of the DASH/HLS manifests in it, for a player")


async def serve_directory(
    directory: Annotated[str, Field(description="A folder in the output directory, such as a DASH/HLS one")],
    port: Port = 0,
) -> Annotated[CallToolResult, JobStatus[Served]]:
    """Serve a folder of the output directory over HTTP, so that a player can open a DASH or HLS stream.
    Anyone with the URL can read the folder; it is reachable from this machine only, unless the server was
    set up otherwise. Returns a session_id; close_session stops it, and so does not using it for a while.
    """
    root = settings().output_dir
    folder = (root / directory).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir():
        raise ToolError(f"{directory!r} is not a folder in the output directory {str(root)!r}.")

    def work(job: jobs.Job):
        sock, base = _listen(port)
        with sock:
            # players on other sites may fetch it (CORS), so the address must not be guessable
            token = secrets.token_urlsafe(16)
            url = f"{base}/{token}/"
            names = sorted(p.name for p in folder.iterdir() if p.suffix in (".m3u8", ".mpd") and p.name[0] != ".")
            main = [n for n in names if not n.startswith("stream_")]  # variant playlists are found through the main one
            data = Served(url=url, manifests=[url + quote(n) for n in main or names])
            files = CORSMiddleware(StaticFiles(directory=folder), allow_origins=["*"], allow_methods=["GET"],
                                   allow_headers=["*"], expose_headers=["*"])
            _run(job, Starlette(routes=[Mount(f"/{token}", files)]), sock, data)
        return data, []

    return await jobs.run_live("serve_directory", work)


class Preview(BaseModel):
    url: str = Field(description="Page to open in a browser")
    video_url: str = Field(description="The bare MJPEG stream, for an <img> tag or a player")
    mode: Literal["mjpeg", "h264"]


async def start_preview_server(
    session_id: SessionId = None,
    source: Source = None,
    mode: Annotated[Literal["mjpeg", "h264"], Field(
        description="h264 needs source and a current browser, and uses far less bandwidth")] = "mjpeg",
    quality: Annotated[int, Field(ge=10, le=95, description="JPEG quality")] = 80,
    max_dim: Annotated[int, Field(ge=64, le=3840, description="Longest side of the picture; session_id only")] = 1280,
    port: Port = 0,
) -> Annotated[CallToolResult, JobStatus[Preview]]:
    """Show a live picture on a web page (WebGear). With session_id, any number of people can watch while
    the session is used for other things too. With source, the page plays it for one viewer. Reachable from
    this machine only, unless the server was set up otherwise. Returns a session_id; close_session stops it.
    """
    feed_job = one_of(source, session_id)
    if feed_job and mode == "h264":
        raise ToolError("mode=h264 needs source; a session is shown as mjpeg.")
    src, opts = await asyncio.to_thread(live_source, source) if source else ("", [])

    def work(job: jobs.Job):
        sock, base = _listen(port)
        data = Preview(url=f"{base}/", video_url=f"{base}/video", mode=mode)

        async def frames() -> AsyncIterator[bytes]:
            feed: Feed = feed_job.feed
            while not job.cancel.is_set() and (frame := feed.grab()) is not None:
                seen = feed.count
                jpeg = await asyncio.to_thread(media.to_jpeg, frame, max_dim, quality)
                yield b"--frame\r\nContent-Type:image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                while feed.count == seen and not job.cancel.is_set() and not feed.job.done:
                    await asyncio.sleep(0.005)

        # WebGear copies its page to a folder it can write to
        with sock, tempfile.TemporaryDirectory(prefix="fmm-preview-", ignore_cleanup_errors=True) as folder:
            page: dict[str, Any] = {"custom_data_location": folder, "jpeg_compression_quality": quality}
            if not feed_job:
                page |= {"source": src, "api": Backend.FFGEAR, "streaming_mode": mode, "frame_size_reduction": 0,
                         "custom_ffmpeg": settings().ffmpeg, "-ffprefixes": opts}
            try:
                web = WebGear(logging=False, **page)
            except (RuntimeError, ValueError) as e:
                raise ToolError(f"Cannot preview the source: {e}") from None
            if feed_job:
                web.config["generator"] = frames
            try:
                _run(job, web(), sock, data, web.shutdown)
            finally:
                with contextlib.suppress(Exception):
                    web.shutdown()
        return data, []

    return await jobs.run_live("start_preview_server", work)


SERVES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)
TOOLS = [(serve_directory, SERVES), (start_preview_server, SERVES)]
