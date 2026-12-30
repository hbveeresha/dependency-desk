"""MCP server (origin B side). Run: uvicorn server:app --port 8000"""

import contextlib
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

import osv

PAGE_ORIGINS = [
    "http://localhost:5500",
    "http://localhost:5600",
]

log = logging.getLogger("uvicorn.error")
mcp = MCPServer("osv-lookup")


@mcp.tool()
async def check_package(package: str, version: str) -> dict[str, Any]:
    """Check one PyPI release against OSV."""
    return await osv.check(package, version)


mcp_app = mcp.streamable_http_app(
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "localhost:8000",
            "127.0.0.1:8000",
        ],
        allowed_origins=PAGE_ORIGINS,
    ),
)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def record(request: Request, call_next):
    # Every hit, preflights included.
    log.info(
        "HIT %s %s origin=%s",
        request.method,
        request.url.path,
        request.headers.get("origin"),
    )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=PAGE_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=[
        "Content-Type",
        "Accept",
        "Mcp-Session-Id",
        "MCP-Protocol-Version",
    ],
    expose_headers=["Mcp-Session-Id"],
)

app.mount("/", mcp_app)