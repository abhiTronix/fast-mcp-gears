"""Send an open source's pictures to another machine, or receive them,
with NetGear (group `network`).

The receiver listens and the sender connects, in every pattern.
NetGear_Async speaks a different format, so both ends must be of the
same kind.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import ipaddress
import math
import os
import socket
import subprocess
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Annotated, Any, Literal

import cv2
import numpy as np
import zmq
import zmq.auth
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ToolAnnotations
from pydantic import BaseModel, Field
from vidgear.gears import NetGear
from vidgear.gears.asyncio import NetGear_Async
from vidgear.gears.helper import generate_auth_certificates

from fast_mcp_gears import jobs, safety
from fast_mcp_gears.config import settings
from fast_mcp_gears.jobs import JobStatus
from fast_mcp_gears.tools import WRITES, needs
from fast_mcp_gears.tools.live import (
    Feed,
    LiveInfo,
    MaxDuration,
    OpenSession,
    newest,
    open_session,
)

PATTERNS = {"pair": 0, "req_rep": 1, "pub_sub": 2, "push_pull": 3}
SECURITY = {None: 0, "stonehouse": 1, "ironhouse": 2}
REPLY_TIMEOUT = 4  # seconds until a sender tries again; after the third time it gives up
MAX_PIXELS = 8192 * 8192

Pattern = Annotated[
    Literal["pair", "req_rep", "pub_sub", "push_pull"],
    Field(
        description="Same on both ends. pair and req_rep confirm every frame, pub_sub and "
        "push_pull are faster. With several receivers, pub_sub gives all of them every "
        "frame; req_rep and push_pull share the frames out"
    ),
]
Protocol = Annotated[
    Literal["tcp", "ipc"], Field(description="ipc = between two servers on this machine")
]
Ports = Annotated[list[Annotated[int, Field(ge=1, le=65535)]], Field(min_length=1, max_length=9)]
Address = Annotated[
    str | None,
    Field(
        pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*$",
        description="The receiver's host name or IPv4 address; needed for tcp",
    ),
]
Secure = Annotated[
    Literal["stonehouse", "ironhouse"] | None,
    Field(
        description="Encrypt. stonehouse: the sender knows the receiver's key; ironhouse: both "
        "know each other's. Same on both ends, with the same keys from generate_netgear_keys"
    ),
]


class Link(BaseModel):
    endpoints: list[str]
    pattern: str
    secure: str | None
    picture: LiveInfo | None = Field(None, description="For a receiver, once pictures arrive")


# --------------------------------------------------- addresses and keys


def _home() -> Path:
    """Keys and sockets: not below the output directory, whose files
    anyone with a link can read.
    """
    path = Path.home() / ".fast-mcp-gears"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def _security(secure: str | None) -> dict[str, Any]:
    if not secure:
        return {}
    if not (_home() / ".vidgear/keys/private_keys").is_dir():
        # NetGear would make new ones, which the other end does not know
        raise ToolError(
            "There are no keys yet; call generate_netgear_keys, or copy them from the other "
            "machine."
        )
    return {"secure_mode": SECURITY[secure], "custom_cert_location": str(_home())}


def _endpoints(protocol: str, host: str, ports: list[int]) -> tuple[str, list[str]]:
    """`(address for NetGear, endpoints as shown)`. NetGear itself adds
    the port when there are several.
    """
    if len(set(ports)) != len(ports):
        raise ToolError("Give every port once.")
    if protocol == "tcp":
        return host, [f"tcp://{host}:{p}" for p in ports]
    if not zmq.has("ipc"):
        raise ToolError("ipc is not available on this system; use tcp.")
    base = _home() / "ipc"
    base.mkdir(mode=0o700, exist_ok=True)
    return str(base / "netgear"), [f"ipc://{base / 'netgear'}-{p}" for p in ports]


def _own(protocol: str, ports: list[int]) -> tuple[str, list[str]]:
    """Where a receiver listens. ZeroMQ does not look names up for that,
    and NetGear_Async reports a port in use only after it has started,
    so both are done here.
    """
    host = settings().bind_host
    if protocol == "tcp":
        try:
            host = str(socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)[0][4][0])
            for port in ports:
                socket.create_server((host, port)).close()
        except OSError as e:
            raise ToolError(
                f"Cannot listen on {host} (NetGear needs IPv4), ports {ports}: {e}."
            ) from None
    return _endpoints(protocol, host, ports)


async def _target(
    protocol: str, address: str | None, ports: list[int], check: bool = True
) -> tuple[str, list[str]]:
    if (protocol == "tcp") != (address is not None):
        raise ToolError("tcp needs the receiver's address, and ipc takes none.")
    if address and check:
        await asyncio.to_thread(
            safety.check_host, address, ports[0], settings().allow_private_urls
        )
    return _endpoints(protocol, address or "", ports)


class Keys(BaseModel):
    directory: str = Field(description="Copy this folder to the same place on the other machine")
    created: bool = Field(description="False: these keys existed already")
    fingerprints: dict[str, str] = Field(
        description="Of the public keys; they must be equal on both machines"
    )


def generate_netgear_keys(
    overwrite: Annotated[
        bool,
        Field(
            description="Replace existing keys. Machines with the old ones can no longer connect"
        ),
    ] = False,
) -> Keys:
    """Make the key pairs for NetGear's secure modes, or show which ones
    this machine has. Both ends need the same folder, so it must be
    copied once over a safe channel. Secret keys are never returned.
    """
    existed = (_home() / ".vidgear/keys/private_keys").is_dir() and not overwrite
    folder, _, public = generate_auth_certificates(str(_home()), overwrite=overwrite)
    prints = {
        name: hashlib.sha256(
            zmq.auth.load_certificate(Path(public) / f"{name}.key")[0]
        ).hexdigest()[:16]
        for name in ("server", "client")
    }
    return Keys(directory=folder, created=not existed, fingerprints=prints)


# ------------------------------------------------------------- pictures


def _bgr(frame: Any) -> np.ndarray | None:
    """A frame from a peer as BGR, or None when it is no picture."""
    if frame.dtype != np.uint8 or frame.ndim not in (2, 3) or not 0 < frame.size <= 4 * MAX_PIXELS:
        return None
    if frame.ndim == 2 or frame.shape[2] == 1:
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    if frame.shape[2] == 4:
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    return frame if frame.shape[2] == 3 else None


class _Inbox:
    """Puts received frames into the session's feed. The picture keeps
    the size of the first frame, because recorders and broadcasts cannot
    change theirs. Several senders share it as a grid, in the order of
    `ports`.
    """

    def __init__(self, job: jobs.Job, label: str, ports: list[int]):
        self.job, self.ports = job, [str(p) for p in ports]
        self.cols = math.ceil(math.sqrt(len(ports)))
        self.feed = Feed(job, label, 25)
        self.sheet: np.ndarray | None = None

    def put(self, frame: Any, port: Any = None) -> None:
        if (frame := _bgr(frame)) is None or (len(self.ports) > 1 and str(port) not in self.ports):
            return
        if self.sheet is None:
            h, w = frame.shape[:2]
            self.sheet = np.zeros(
                (h * math.ceil(len(self.ports) / self.cols), w * self.cols, 3), np.uint8
            )
        h, w = (
            self.sheet.shape[0] // math.ceil(len(self.ports) / self.cols),
            self.sheet.shape[1] // self.cols,
        )
        if frame.shape[:2] != (h, w):
            frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        if len(self.ports) > 1:
            row, col = divmod(self.ports.index(str(port)), self.cols)
            self.sheet = self.sheet.copy()  # readers still hold the old one
            self.sheet[row * h : (row + 1) * h, col * w : (col + 1) * w] = frame
            frame = self.sheet
        self.feed.put(frame)
        self.job.feed = self.feed
        if self.feed.count == 50:  # senders do not say their rate
            self.feed.fps = min(
                120, max(1, round((self.feed.info().measured_fps or 25) / len(self.ports)))
            )


@contextlib.contextmanager
def _netgear(job: jobs.Job, what: str, **options: Any) -> Iterator[NetGear]:
    try:
        gear = NetGear(logging=False, **options)
    except (RuntimeError, ValueError, OSError, AssertionError) as e:
        cause = f" ({e.__cause__})" if e.__cause__ else ""
        raise ToolError(f"Cannot {what}: {e}{cause}") from None
    lock = threading.Lock()

    def close() -> None:
        with lock:  # closing twice is fine, at the same time is not
            gear.close()

    if options.get(
        "receive_mode"
    ):  # `recv` waits without end; closing takes time, so not on the event loop
        job.on_stop = lambda: threading.Thread(target=close, daemon=True).start()
    try:
        yield gear
    except (RuntimeError, zmq.Again) as e:
        raise ToolError(f"The other end does not answer: {e}") from None
    finally:
        close()


# -------------------------------------------------------------- NetGear


async def _ssh(server: str) -> None:
    """Log in once. The tunnel would otherwise ask for a password on
    this machine's terminal and hang.
    """
    host, _, port = server.partition(":")
    await asyncio.to_thread(
        safety.check_host, host.rpartition("@")[2], int(port or 22), settings().allow_private_urls
    )
    cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        *(["-p", port] if port else []),
        host,
        "exit",
    ]
    try:
        login = await asyncio.to_thread(
            subprocess.run,
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ToolError(f"Cannot run ssh: {type(e).__name__}.") from None
    if login.returncode:
        raise ToolError(
            f"ssh cannot log in to {server} without a password: {login.stderr.strip()[-300:]}"
        )


async def start_netgear_sender(
    session_id: OpenSession,
    ports: Annotated[
        Ports, Field(description="The receiver's port, or one port for each of several receivers")
    ],
    address: Address = None,
    protocol: Protocol = "tcp",
    pattern: Pattern = "pair",
    multi_server: Annotated[
        bool, Field(description="The receiver has several ports, for several senders")
    ] = False,
    secure: Secure = None,
    jpeg_quality: Annotated[
        int | None, Field(ge=10, le=100, description="null = raw, which is far bigger")
    ] = 90,
    ssh_tunnel: Annotated[
        str | None,
        Field(
            pattern=r"^([A-Za-z0-9_][\w.-]*@)?[A-Za-z0-9][A-Za-z0-9.-]*(:\d{1,5})?$",
            description="user@host[:port] to go through; address is then as seen from there. "
            "Only with keys that ssh uses without asking (agent or ~/.ssh/config), not on "
            "Windows",
        ),
    ] = None,
    max_duration: MaxDuration = None,
) -> Annotated[CallToolResult, JobStatus[Link]]:
    """Send an open_source session's pictures to a NetGear receiver on
    another machine: this server's start_netgear_receiver, or any
    VidGear program. Start the receiver first. Returns a session_id;
    close_session ends it and tells the receiver.
    """
    feed: Feed = open_session(session_id).feed
    if (multi_server or len(ports) > 1) and pattern == "pair":
        raise ToolError("pair connects one sender to one receiver; use another pattern for more.")
    if multi_server and len(ports) > 1:
        raise ToolError("Several receivers and a receiver for several senders do not go together.")
    if ssh_tunnel:
        if protocol != "tcp" or multi_server or len(ports) > 1:
            raise ToolError("ssh_tunnel needs tcp and a single sender and receiver.")
        if os.name == "nt":
            raise ToolError("ssh_tunnel is not available on Windows.")
        await _ssh(ssh_tunnel)
    several = len(ports) > 1 or multi_server
    host, endpoints = await _target(protocol, address, ports, check=not ssh_tunnel)
    options: dict[str, Any] = {
        "address": host if protocol == "tcp" or several else f"{host}-{ports[0]}",
        "protocol": protocol,
        "port": [str(p) for p in ports] if len(ports) > 1 else str(ports[0]),
        "pattern": PATTERNS[pattern],
        "multiclient_mode": len(ports) > 1,
        "multiserver_mode": multi_server,
        "max_retries": 3,
        "request_timeout": REPLY_TIMEOUT,
        "jpeg_compression": jpeg_quality is not None,
        "jpeg_compression_quality": jpeg_quality or 90,
        **await asyncio.to_thread(_security, secure),
    }
    if pattern in ("pair", "req_rep"):
        # Do not wait for room to send. Every frame is confirmed, so
        # there always is, except when a receiver with other `secure`
        # settings has refused us: then it would wait forever.
        options["flag"] = zmq.NOBLOCK
    if ssh_tunnel:
        options["ssh_tunnel_mode"] = ssh_tunnel
    data = Link(endpoints=endpoints, pattern=pattern, secure=secure)

    def work(job: jobs.Job):
        with _netgear(job, "connect", **options) as gear:
            for frame in newest(job, feed, max_duration):
                start = time.monotonic()
                gear.send(frame)
                # an unanswered frame returns too, after the timeout,
                # which Windows can measure a little short
                if not job.ready.is_set() and time.monotonic() - start < REPLY_TIMEOUT / 2:
                    job.publish(data)
        if not job.ready.is_set() and not job.cancel.is_set():
            raise ToolError("No receiver answered.")
        return data, []

    return await jobs.run_live("start_netgear_sender", work)


async def start_netgear_receiver(
    ports: Annotated[
        Ports, Field(description="Port to listen on, or one port for each of several senders")
    ],
    protocol: Protocol = "tcp",
    pattern: Pattern = "pair",
    multi_client: Annotated[
        bool, Field(description="The sender has several receivers; this is one of them")
    ] = False,
    secure: Secure = None,
    allowed_ips: Annotated[
        list[str] | None,
        Field(
            min_length=1,
            max_length=64,
            description="Only accept senders with these IP addresses; needs secure",
        ),
    ] = None,
) -> Annotated[CallToolResult, JobStatus[Link]]:
    """Listen for the pictures of a NetGear sender, or of several as one
    grid. Returns a session_id at once; when pictures arrive it works
    like one from open_source: read_frames, start_recording,
    start_preview_server. It listens on this machine only, unless the
    server was set up otherwise. It ends when the senders do, with
    close_session, or when nothing has used it for a while.
    """
    if (multi_client or len(ports) > 1) and pattern == "pair":
        raise ToolError("pair connects one sender to one receiver; use another pattern for more.")
    if multi_client and len(ports) > 1:
        raise ToolError("Several senders and a sender for several receivers do not go together.")
    if allowed_ips:
        if not secure or protocol != "tcp":
            raise ToolError("allowed_ips works only with secure and tcp.")
        try:
            allowed_ips = [str(ipaddress.ip_address(ip)) for ip in allowed_ips]
        except ValueError as e:
            raise ToolError(f"allowed_ips: {e}.") from None
    several = len(ports) > 1 or multi_client
    host, endpoints = _own(protocol, ports)
    options: dict[str, Any] = {
        "address": host if protocol == "tcp" or several else f"{host}-{ports[0]}",
        "protocol": protocol,
        "port": [str(p) for p in ports] if len(ports) > 1 else str(ports[0]),
        "pattern": PATTERNS[pattern],
        "receive_mode": True,
        "multiserver_mode": len(ports) > 1,
        "multiclient_mode": multi_client,
        # wait for a sender as long as the session lives; after a long
        # silence the socket is made anew
        "max_retries": 1_000_000,
        "request_timeout": 60,
        **await asyncio.to_thread(_security, secure),
        **({"allowed_ips": allowed_ips} if allowed_ips else {}),
    }

    def work(job: jobs.Job):
        inbox = _Inbox(job, endpoints[0], ports)
        with _netgear(job, "listen", **options) as gear:
            job.publish(_info(job, Link(endpoints=endpoints, pattern=pattern, secure=secure)))
            while not job.cancel.is_set() and (got := gear.recv()) is not None:
                if len(ports) > 1:
                    inbox.put(got[2], got[0])
                else:
                    inbox.put(got)
        return _info(job, Link(endpoints=endpoints, pattern=pattern, secure=secure))(), []

    return await jobs.run_live("start_netgear_receiver", work)


def _info(job: jobs.Job, data: Link) -> Callable[[], Link]:
    return lambda: data.model_copy(update={"picture": job.feed and job.feed.info()})


# -------------------------------------------------------- NetGear_Async


async def start_netgear_async(
    role: Literal["send", "receive"],
    port: Annotated[int, Field(ge=1, le=65535)],
    session_id: Annotated[
        str | None, Field(description="role=send: the open_source session to send")
    ] = None,
    address: Address = None,
    protocol: Protocol = "tcp",
    pattern: Pattern = "pair",
    secure: Secure = None,
    max_duration: MaxDuration = None,
) -> Annotated[CallToolResult, JobStatus[Link]]:
    """Send or receive pictures like start_netgear_sender and
    start_netgear_receiver, for programs that use VidGear's
    NetGear_Async (0.3.8 or newer), which speaks another format. Frames
    go uncompressed, so it wants a fast network. Between two of these
    servers, the other two tools are the better choice.
    """
    needs("msgspec")
    sending = role == "send"
    if sending != (session_id is not None) or (not sending and address):
        raise ToolError(
            "role=send needs session_id; role=receive takes neither session_id nor address."
        )
    feed: Feed | None = open_session(session_id).feed if session_id else None
    if sending:
        host, endpoints = await _target(protocol, address, [port])
    else:
        host, endpoints = _own(protocol, [port])
    options: dict[str, Any] = {
        "address": host if protocol == "tcp" else f"{host}-{port}",
        "port": str(port),
        "protocol": protocol,
        "pattern": PATTERNS[pattern],
        "receive_mode": not sending,
        # how long a receiver waits for the next frame, and a sender for
        # its reply
        "timeout": REPLY_TIMEOUT if sending else settings().max_live_seconds,
        **await asyncio.to_thread(_security, secure),
    }
    data = Link(endpoints=endpoints, pattern=pattern, secure=secure)

    def work(job: jobs.Job):
        async def pictures() -> AsyncIterator[np.ndarray]:
            frames, sent = newest(job, feed, max_duration), 0
            while (frame := await asyncio.to_thread(next, frames, None)) is not None:
                yield frame
                sent += 1  # it asks for another one when the receiver has confirmed the last
                if sent == 1:
                    job.publish(data)

        async def transfer() -> None:
            loop, task = asyncio.get_running_loop(), asyncio.current_task()

            def stop() -> None:
                with contextlib.suppress(RuntimeError):  # the loop has ended by itself
                    loop.call_soon_threadsafe(task.cancel)

            if not (
                sending and pattern == "pub_sub"
            ):  # that one never waits for the other end, and ends by itself
                job.on_stop = stop
            job.check()
            async with NetGear_Async(logging=False, **options) as gear:
                if sending:
                    gear.config["generator"] = pictures()
                    await gear.launch().task
                    return
                inbox = _Inbox(job, endpoints[0], [port])
                job.publish(_info(job, data))
                async for frame in gear.recv_generator():
                    inbox.put(frame)

        try:
            asyncio.run(transfer())
        except asyncio.CancelledError:
            pass  # closed
        except TimeoutError:
            raise ToolError("The other end does not answer.") from None
        except (RuntimeError, ValueError, OSError) as e:
            raise ToolError(f"The connection failed: {e}") from None
        return _info(job, data)(), []

    return await jobs.run_live("start_netgear_async", work)


SENDS = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)
RECEIVES = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
)
TOOLS = [
    (start_netgear_sender, SENDS),
    (start_netgear_receiver, RECEIVES),
    (start_netgear_async, SENDS),
    (generate_netgear_keys, WRITES),
]
