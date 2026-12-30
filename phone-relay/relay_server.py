import asyncio
import base64
import hmac
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

MCP_PATH_SECRET = os.getenv("MCP_PATH_SECRET", "")
PHONE_AGENT_TOKEN = os.getenv("PHONE_AGENT_TOKEN", "")
MAX_BODY = 2 * 1024 * 1024
REQUEST_TIMEOUT = 110
POLL_TIMEOUT = 20

app = FastAPI(title="Freefall Phone Relay", version="0.1.0")
tasks: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
pending: dict[str, asyncio.Future] = {}
agent_last_seen = 0.0


def check_token(supplied: str | None, expected: str, label: str) -> None:
    if len(expected) < 32:
        raise HTTPException(503, f"{label} is not configured")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, "Unauthorized")


def safe_headers(headers, allowed: set[str]) -> dict[str, str]:
    return {k.lower(): v for k, v in headers.items() if k.lower() in allowed}


@app.get("/healthz")
async def healthz():
    return {
        "status": "ok",
        "version": "0.1.0",
        "phone_connected": (time.time() - agent_last_seen) < 45,
        "pending_requests": len(pending),
    }


@app.get("/agent/poll")
async def agent_poll(x_agent_token: str | None = Header(default=None)):
    global agent_last_seen
    check_token(x_agent_token, PHONE_AGENT_TOKEN, "Phone agent token")
    agent_last_seen = time.time()
    try:
        task = await asyncio.wait_for(tasks.get(), timeout=POLL_TIMEOUT)
        return {"task": task}
    except asyncio.TimeoutError:
        return JSONResponse({"task": None}, status_code=200)


class AgentResult(BaseModel):
    request_id: str = Field(min_length=36, max_length=36)
    status_code: int = Field(ge=100, le=599)
    headers: dict[str, str] = Field(default_factory=dict)
    body_b64: str = Field(default="", max_length=3 * 1024 * 1024)


@app.post("/agent/result")
async def agent_result(
    result: AgentResult,
    x_agent_token: str | None = Header(default=None),
):
    global agent_last_seen
    check_token(x_agent_token, PHONE_AGENT_TOKEN, "Phone agent token")
    agent_last_seen = time.time()
    future = pending.get(result.request_id)
    if future is None or future.done():
        raise HTTPException(404, "Request is no longer pending")
    try:
        body = base64.b64decode(result.body_b64, validate=True)
    except Exception:
        raise HTTPException(400, "Invalid response body encoding")
    if len(body) > MAX_BODY:
        raise HTTPException(413, "Response too large")
    response_headers = safe_headers(
        result.headers,
        {"content-type", "mcp-session-id", "mcp-protocol-version", "cache-control", "retry-after"},
    )
    future.set_result((result.status_code, response_headers, body))
    return {"accepted": True}


@app.api_route("/mcp/{path_secret}", methods=["GET", "POST", "DELETE"])
async def mcp_proxy(request: Request, path_secret: str):
    # ChatGPT custom MCP connections support OAuth or no-auth, not fixed bearer API keys.
    # A high-entropy URL path secret protects this single-user endpoint over HTTPS.
    check_token(path_secret, MCP_PATH_SECRET, "MCP path secret")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "Request too large")

    request_id = str(uuid.uuid4())
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    pending[request_id] = future

    forwarded_headers = safe_headers(
        request.headers,
        {"content-type", "accept", "mcp-session-id", "mcp-protocol-version", "last-event-id"},
    )
    forwarded_headers["x-relay-method"] = request.method
    query = request.url.query
    path = "/mcp" + (("?" + query) if query else "")

    task = {
        "request_id": request_id,
        "method": request.method,
        "path": path,
        "headers": forwarded_headers,
        "body_b64": base64.b64encode(body).decode("ascii"),
    }
    try:
        try:
            tasks.put_nowait(task)
        except asyncio.QueueFull:
            raise HTTPException(503, "Relay queue is full")
        try:
            status_code, headers, response_body = await asyncio.wait_for(
                future, timeout=REQUEST_TIMEOUT
            )
        except asyncio.TimeoutError:
            raise HTTPException(504, "Phone did not complete the MCP request in time")
        return Response(content=response_body, status_code=status_code, headers=headers)
    finally:
        pending.pop(request_id, None)


@app.get("/")
async def root():
    return {
        "service": "Freefall Phone Relay",
        "mcp_endpoint": "/mcp/{path_secret}",
        "health": "/healthz",
        "note": "Phone must be connected for MCP requests to complete.",
    }
