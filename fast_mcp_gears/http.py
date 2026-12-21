"""The HTTP transport: one server for many clients, whose jobs go on
while they are away.

Each token is a user of its own: nobody sees or closes the sessions of
another token. A job started with `background=true` belongs to the
token, not to the connection, so its result can be read later from a new
one.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse

from fast_mcp_gears import safety
from fast_mcp_gears.config import Settings, settings


class _Tokens:
    def __init__(self, tokens: tuple[str, ...]):
        self.tokens = tokens

    async def verify_token(self, token: str) -> AccessToken | None:
        for known in self.tokens:
            if hmac.compare_digest(known.encode(), token.encode()):
                return AccessToken(
                    token=token,
                    client_id=hashlib.sha256(known.encode()).hexdigest()[:16],
                    scopes=[],
                )
        return None


def auth(cfg: Settings) -> dict[str, Any]:
    """`MCPServer` arguments that make it ask for a bearer token."""
    if not (cfg.http_port and cfg.http_tokens):
        return {}
    # the SDK wants an issuer, but nothing shows it: fixed tokens have
    # no OAuth server
    return {
        "token_verifier": _Tokens(cfg.http_tokens),
        "auth": AuthSettings(issuer_url="http://localhost", resource_server_url=None),
    }


class Guard:
    """Refuses requests that a web page on another site makes: by their
    Origin, and without a token also by their Host (DNS rebinding). With
    one, any name of this server will do: such a page does not know the
    token.
    """

    def __init__(self, app: Any, any_host: bool):
        self.app, self.any_host = app, any_host

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            # ponytail: any localhost port counts as this server, so
            # without a token another local web app's page passes; a
            # token closes that
            try:
                local = origin is None or urlsplit(origin).hostname in (
                    "localhost",
                    "127.0.0.1",
                    "::1",
                )
            except ValueError:
                local = False
            if not local or not (self.any_host or safety.known_host(headers.get("host", ""))):
                await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def app(mcp: MCPServer) -> Guard:
    # `Guard` replaces the SDK's own check, which knows only fixed lists
    # of names
    inner = mcp.streamable_http_app(
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)
    )
    return Guard(inner, any_host=bool(settings().http_tokens))


def serve(mcp: MCPServer) -> None:
    """Serve `/mcp` until SIGTERM or SIGINT; uvicorn then ends the app's
    lifespan, which stops every job.
    """
    cfg = settings()
    uvicorn.run(
        app(mcp),
        host=cfg.bind_host,
        port=cfg.http_port,
        log_level="warning",
        timeout_graceful_shutdown=2,
    )
