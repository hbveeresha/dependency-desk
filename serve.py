"""uvicorn serve:a --port 5500   and   uvicorn serve:b --port 5600"""

import json, logging, os, time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

log = logging.getLogger("uvicorn.error")
LIMIT = int(os.environ.get("MAX_MODEL_CALLS", "50"))
used = 0
recent = []  # call times in the last minute


def make(name):
    app = FastAPI()

    @app.middleware("http")
    async def record(request: Request, call_next):
        log.info(
            "HIT %s %s %s origin=%s auth=%s",
            name,
            request.method,
            request.url.path,
            request.headers.get("origin"),
            "authorization" in request.headers,
        )
        response = await call_next(request)
        path = request.url.path.lower()
        if request.method == "GET" and (path == "/" or path.endswith((".html", ".js", ".mjs", ".json"))):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app


a, b = make("A"), make("B")

b.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500"],
    allow_methods=["GET"],
)


def trusted_model_settings(agent_name, requested_timeout_ms=None, config_path=None, default_model=None):
    """Resolve per-agent limits only from this server's trusted Desk config."""
    model_name = default_model
    max_completion_tokens = 4096
    timeout_seconds = float(os.environ.get("MODEL_TIMEOUT_SECONDS", "60"))
    config_file = Path(config_path) if config_path else Path(__file__).resolve().parent / "site_a" / "desk.template.json"
    try:
        config = json.loads(config_file.read_text(encoding="utf-8"))
        for agent in config.get("tools", []):
            if agent.get("name") != agent_name:
                continue
            llm_config = agent.get("llm_config") or {}
            configured_model = llm_config.get("model_name")
            tokens = llm_config.get("max_completion_tokens")
            timeout_ms = llm_config.get("timeout_ms")
            if isinstance(configured_model, str) and configured_model and configured_model != "default":
                model_name = configured_model
            if isinstance(tokens, int) and not isinstance(tokens, bool) and tokens > 0:
                max_completion_tokens = tokens
            if isinstance(timeout_ms, int) and not isinstance(timeout_ms, bool) and timeout_ms > 0:
                timeout_seconds = timeout_ms / 1000
            break
    except (OSError, ValueError, TypeError):
        pass

    try:
        requested = int(requested_timeout_ms)
    except (TypeError, ValueError):
        requested = None
    if requested and requested > 0:
        timeout_seconds = min(timeout_seconds, requested / 1000)
    return {"model_name": model_name, "max_completion_tokens": max_completion_tokens,
            "timeout_seconds": timeout_seconds}


def local_ollama_api_base(upstream):
    """Return the native API base only for a local Ollama OpenAI-compatible URL."""
    try:
        parsed = urlsplit(upstream)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or parsed.port != 11434 or host not in {"localhost", "127.0.0.1", "::1"}:
            return None
        path = parsed.path.rstrip("/")
        if path.endswith("/v1"):
            path = path[:-3]
        return urlunsplit((parsed.scheme, parsed.netloc, path, "", "")).rstrip("/")
    except (TypeError, ValueError):
        return None


async def ollama_thinking_values(upstream, model_name):
    """Read supported thinking controls from local Ollama /api/show."""
    api_base = local_ollama_api_base(upstream)
    if not api_base:
        return None
    try:
        async with httpx.AsyncClient(timeout=3) as metadata_client:
            response = await metadata_client.post(f"{api_base}/api/show", json={"model": model_name})
            response.raise_for_status()
            metadata = response.json().get("thinking")
            values = metadata.get("values") if isinstance(metadata, dict) else None
            return values if isinstance(values, list) else None
    except (httpx.HTTPError, ValueError, TypeError):
        log.warning("MODEL_METADATA model=%s thinking_values=unavailable", model_name)
        return None


def build_outgoing_model_body(body, settings, agent_name, reasoning_effort=None, thinking_values=None):
    """Apply server-trusted model settings and only supported Reporter think controls."""
    outgoing = dict(body)
    outgoing.pop("max_tokens", None)
    outgoing.pop("max_completion_tokens", None)
    outgoing.update(
        model=settings["model_name"],
        max_completion_tokens=settings["max_completion_tokens"],
        n=1,
    )
    if agent_name == "reporter":
        outgoing.pop("reasoning_effort", None)
        outgoing.pop("think", None)
        if isinstance(thinking_values, list) and any(value is False for value in thinking_values):
            outgoing["think"] = False
    elif reasoning_effort:
        outgoing["reasoning_effort"] = reasoning_effort
    return outgoing


def sanitized_model_settings(body, agent_name, timeout_seconds, thinking_values=None):
    values_known = isinstance(thinking_values, list)
    return {
        "agent": agent_name or "default",
        "model": body.get("model"),
        "max_completion_tokens": body.get("max_completion_tokens"),
        "max_tokens": body.get("max_tokens"),
        "reasoning_effort": body.get("reasoning_effort"),
        "think": body.get("think"),
        "thinking_values": thinking_values if values_known else None,
        "think_false_supported": any(value is False for value in thinking_values) if values_known else None,
        "stream_options_include_usage": bool((body.get("stream_options") or {}).get("include_usage")),
        "timeout_seconds": timeout_seconds,
    }


@a.get("/desk.network.json")
def desk():
    peer = os.environ.get("PEER", "evidence")

    text = (
        open("site_a/desk.template.json")
        .read()
        .replace("PEER_URL", f"http://localhost:5600/{peer}")
    )

    if peer == "many":  # desk must call five peers
        data = json.loads(text.replace("/many", "/e1"))

        data["tools"][0]["instructions"] = (
            "Call every one of your e1 to e5 tools once, "
            "then report which answered."
        )

        data["tools"][0]["tools"] = [
            f"http://localhost:5600/e{i}" for i in range(1, 6)
        ]

        text = json.dumps(data)

    return Response(text, media_type="application/json")


@a.post("/v1/chat/completions")
async def model(request: Request):
    """Default model route. The publisher key stays here; visitor headers are not forwarded."""

    global used

    # Origin is forgeable and is not authentication.
    # Keep this on localhost until deployment is redesigned.
    if request.headers.get("origin") != "http://localhost:5500":
        raise HTTPException(403, "origin not allowed")

    if used >= LIMIT:
        raise HTTPException(429, "model call limit reached")

    now = time.monotonic()

    recent[:] = [t for t in recent if now - t < 60]

    if len(recent) >= 10:
        raise HTTPException(429, "too many calls this minute")

    raw = b""

    async for part in request.stream():
        raw += part

        if len(raw) > 32_000:
            raise HTTPException(413, "request too large")

    body = json.loads(raw)

    recent.append(now)
    used += 1

    agent_name = request.headers.get("x-nsdeploy-agent", "")
    settings = trusted_model_settings(
        agent_name,
        request.headers.get("x-nsdeploy-timeout-ms"),
        default_model=os.environ["MODEL"],
    )
    upstream = os.environ.get("UPSTREAM", "https://api.openai.com/v1")
    thinking_values = await ollama_thinking_values(upstream, settings["model_name"]) if agent_name == "reporter" else None
    body = build_outgoing_model_body(
        body,
        settings,
        agent_name,
        reasoning_effort=os.environ.get("MODEL_REASONING_EFFORT"),
        thinking_values=thinking_values,
    )
    request_settings = sanitized_model_settings(body, agent_name, settings["timeout_seconds"], thinking_values)
    log.info("OUTGOING_CHAT_SETTINGS %s", json.dumps(request_settings, separators=(",", ":")))

    client = httpx.AsyncClient(
        timeout=settings["timeout_seconds"]
    )

    reply = await client.send(
        client.build_request(
            "POST",
            f"{upstream}/chat/completions",
            json=body,
            headers={
                "Authorization": f"Bearer {os.environ['MODEL_API_KEY']}"
            },
        ),
        stream=True,
    )

    async def relay():
        try:
            async for chunk in reply.aiter_bytes():
                yield chunk
        finally:
            await reply.aclose()
            await client.aclose()

    return StreamingResponse(
        relay(),
        reply.status_code,
        media_type=reply.headers.get("content-type"),
        headers={"X-Nsdeploy-Model-Settings": json.dumps(request_settings, separators=(",", ":"))},
    )


@b.get("/redir/agent-manifest.json")
def redirect():
    # 127.0.0.1 is a different origin from localhost.
    return Response(
        status_code=307,
        headers={
            "Location": "http://127.0.0.1:5600/agent-manifest.json",
            "Access-Control-Allow-Origin": "http://localhost:5500",
        },
    )


a.mount("/", StaticFiles(directory="site_a", html=True))
b.mount("/", StaticFiles(directory="site_b"))
