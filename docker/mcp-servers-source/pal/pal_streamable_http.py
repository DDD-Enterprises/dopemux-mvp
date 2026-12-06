#!/usr/bin/env python3
"""Persistent streamable-HTTP front for PAL.

One process serves many MCP clients at /mcp. This replaces the
docker-exec-per-session stdio pattern that leaked python workers.
"""
from __future__ import annotations

import contextlib
import os
from collections.abc import AsyncIterator

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from server import configure_providers, server

PORT = int(os.environ.get("MCP_SERVER_PORT", "3003"))
HOST = os.environ.get("MCP_SERVER_HOST", "0.0.0.0")

session_manager = StreamableHTTPSessionManager(
    app=server,
    json_response=False,
    stateless=False,
    session_idle_timeout=1800,
)


async def health(_: Request) -> JSONResponse:
    return JSONResponse(
        {
            "status": "healthy",
            "server": "pal",
            "transport": "streamable-http",
        }
    )


@contextlib.asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncIterator[None]:
    configure_providers()
    async with session_manager.run():
        yield


async def app(scope: Scope, receive: Receive, send: Send) -> None:
    if scope["type"] == "lifespan":
        await starlette_app(scope, receive, send)
        return
    if scope["type"] == "http" and scope.get("path") == "/health":
        await starlette_app(scope, receive, send)
        return
    await session_manager.handle_request(scope, receive, send)


starlette_app = Starlette(
    debug=False,
    routes=[Route("/health", health, methods=["GET"])],
    lifespan=lifespan,
)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
