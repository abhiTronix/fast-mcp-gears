"""Local web servers (group `serve`): play a DASH/HLS folder, preview a
live source in a browser.
"""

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
from pydantic import BaseModel, ConfigDict, Field
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from vidgear.gears.asyncio import WebGear, WebGear_RTC
from vidgear.gears.helper import Backend

from fast_mcp_gears import jobs, media, safety
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import needs, secret
from fast_mcp_gears.tools.live import (
    Feed,
    OpenSession,
    SessionId,
    Source,
    live_source,
    one_of,
    open_session,
)

Port = Annotated[int, Field(ge=0, le=65535, description="0 = any free port")]
MAX_VIEWERS = 16


class _Guard:
    """Refuses other sites' pages, marks the session as used, and keeps
    players from caching playlists.
    """

    def __init__(self, app: Any, touch: Callable[[], None]):
        self.app, self.touch = app, touch

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host, origin = headers.get("host", ""), headers.get("origin")
        # browsers let any page open a WebSocket or post a form, so the
        # origin must be our own page
        active = scope["type"] == "websocket" or scope["method"] == "POST"
        if (active and origin and urlsplit(origin).netloc != host) or not safety.known_host(host):
            # read the refused body first: on Windows, answering
            # before it is read often resets the connection, and
            # the 403 is lost
            if scope["type"] == "http":
                while (await receive()).get("more_body"):
                    pass
            await PlainTextResponse("Forbidden", 403)(scope, receive, send)
            return

        async def used(message: Any) -> None:
            self.touch()
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", ()), (b"cache-control", b"no-cache")]
            await send(message)

        await self.app(scope, receive, used)


def _listen(port: int) -> tuple[socket.socket, str]:
    """A listening socket on FMM_BIND_HOST and the base URL to reach
    it.
    """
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
    job: jobs.Job,
    app: Any,
    sock: socket.socket,
    data: BaseModel,
    stop: Callable[[], None] = lambda: None,
) -> None:
    """Serve until the session is closed."""
    server = uvicorn.Server(
        uvicorn.Config(
            _Guard(app, job.touch),
            log_config=None,
            log_level="error",
            access_log=False,
            lifespan="on",
            limit_concurrency=MAX_VIEWERS * 2,
            timeout_graceful_shutdown=2,
            ws="websockets-sansio",
        )
    )

    def on_stop() -> None:
        server.should_exit = True
        stop()

    job.on_stop = on_stop
    if job.cancel.is_set():
        on_stop()
        return
    job.publish(data)  # the socket already listens: early requests wait in its queue
    asyncio.run(server.serve(sockets=[sock]))
    if not job.cancel.is_set():
        raise ToolError("The web server stopped by itself.")


class Served(BaseModel):
    url: str = Field(description="Base URL of the folder; files are below it by name")
    manifests: list[str] = Field(description="URLs of the DASH/HLS manifests in it, for a player")


async def serve_directory(
    directory: Annotated[
        str, Field(description="A folder in the output directory, such as a DASH/HLS one")
    ],
    port: Port = 0,
) -> Annotated[CallToolResult, JobStatus[Served]]:
    """Serve a folder of the output directory over HTTP, so that a
    player can open a DASH or HLS stream. Anyone with the URL can read
    the folder; it is reachable from this machine only, unless the
    server was set up otherwise. Returns a session_id; close_session
    stops it, and so does not using it for a while.
    """
    root = settings().output_dir
    folder = (root / directory).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir():
        raise ToolError(f"{directory!r} is not a folder in the output directory {str(root)!r}.")

    def work(job: jobs.Job):
        sock, base = _listen(port)
        with sock:
            # players on other sites may fetch it (CORS), so the address
            # must not be guessable
            token = secrets.token_urlsafe(16)
            url = f"{base}/{token}/"
            names = sorted(
                p.name
                for p in folder.iterdir()
                if p.suffix in (".m3u8", ".mpd") and p.name[0] != "."
            )
            main = [
                n for n in names if not n.startswith("stream_")
            ]  # variant playlists are found through the main one
            data = Served(url=url, manifests=[url + quote(n) for n in main or names])
            files = CORSMiddleware(
                StaticFiles(directory=folder),
                allow_origins=["*"],
                allow_methods=["GET"],
                allow_headers=["*"],
                expose_headers=["*"],
            )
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
    mode: Annotated[
        Literal["mjpeg", "h264"],
        Field(description="h264 needs source and a current browser, and uses far less bandwidth"),
    ] = "mjpeg",
    quality: Annotated[int, Field(ge=10, le=95, description="JPEG quality")] = 80,
    max_dim: Annotated[
        int, Field(ge=64, le=3840, description="Longest side of the picture; session_id only")
    ] = 1280,
    port: Port = 0,
) -> Annotated[CallToolResult, JobStatus[Preview]]:
    """Show a live picture on a web page (WebGear). With session_id, any
    number of people can watch while the session is used for other
    things too. With source, the page plays it for one viewer. Reachable
    from this machine only, unless the server was set up otherwise.
    Returns a session_id; close_session stops it.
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
        with (
            sock,
            tempfile.TemporaryDirectory(
                prefix="fmm-preview-", ignore_cleanup_errors=True
            ) as folder,
        ):
            page: dict[str, Any] = {
                "custom_data_location": folder,
                "jpeg_compression_quality": quality,
            }
            if not feed_job:
                page |= {
                    "source": src,
                    "api": Backend.FFGEAR,
                    "streaming_mode": mode,
                    "frame_size_reduction": 0,
                    "custom_ffmpeg": settings().ffmpeg,
                    "-ffprefixes": opts,
                }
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


class IceServer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(
        pattern=r"^(stun|turns?):[A-Za-z0-9][A-Za-z0-9.-]*(:\d{1,5})?(\?transport=(udp|tcp))?$",
        description="Such as stun:stun.example.com:3478 or turn:turn.example.com:3478",
    )
    username: str | None = None
    credential_ref: str | None = Field(
        None, description="Name of the password: X for FMM_SECRET_X"
    )


class _Viewed:
    """An open session as WebGear_RTC reads it. Reading counts as use:
    the pictures do not go over HTTP.
    """

    def __init__(self, job: jobs.Job, feed: Feed):
        self.job, self.feed, self.framerate = job, feed, feed.fps

    def read(self) -> Any:
        self.job.touch()
        return self.feed.grab()

    def stop(self) -> None:
        """The session goes on without viewers."""


class WebRTC(BaseModel):
    url: str = Field(description="Page to open in a browser")


async def start_webrtc_server(
    session_id: OpenSession,
    codec: Annotated[
        Literal["auto", "vp8", "h264"], Field(description="auto lets browser and server agree")
    ] = "auto",
    size_reduction: Annotated[
        int, Field(ge=0, lt=90, description="Make the picture smaller by this percentage")
    ] = 0,
    ice_servers: Annotated[
        list[IceServer],
        Field(
            max_length=4,
            description="STUN/TURN servers, only needed for viewers outside this network. "
            "Everyone who opens the page gets to see them, password included",
        ),
    ] = [],  # noqa: B006 (pydantic copies it)
    port: Port = 0,
) -> Annotated[CallToolResult, JobStatus[WebRTC]]:
    """Show an open_source session on a web page over WebRTC: less delay
    and far less bandwidth than start_preview_server, for several
    viewers. The page is reachable from this machine only, unless the
    server was set up otherwise. Returns a session_id; close_session
    stops it.
    """
    needs("aiortc")
    feed: Feed = open_session(session_id).feed
    ice = []
    for s in ice_servers:
        host, _, number = s.url.split(":", 1)[1].partition("?")[0].partition(":")
        await asyncio.to_thread(
            safety.check_host, host, int(number or 3478), settings().allow_private_urls
        )
        ice.append(
            {"urls": s.url}
            | ({"username": s.username} if s.username else {})
            | ({"credential": secret(s.credential_ref)} if s.credential_ref else {})
        )

    def work(job: jobs.Job):
        sock, base = _listen(port)
        data = WebRTC(url=f"{base}/")
        with (
            sock,
            tempfile.TemporaryDirectory(
                prefix="fmm-webrtc-", ignore_cleanup_errors=True
            ) as folder,
        ):
            web = WebGear_RTC(
                logging=False,
                custom_stream=_Viewed(job, feed),
                custom_data_location=folder,
                frame_size_reduction=size_reduction,
                ice_servers=ice,
                **({} if codec == "auto" else {"codec": codec}),
            )
            _run(job, web(), sock, data)
        return data, []

    return await jobs.run_live("start_webrtc_server", work)


SERVES = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
)
TOOLS = [(serve_directory, SERVES), (start_preview_server, SERVES), (start_webrtc_server, SERVES)]
