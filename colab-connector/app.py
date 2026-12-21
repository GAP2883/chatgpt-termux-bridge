import json
import os
import secrets
import threading
import time
import uuid
from collections import deque
from pathlib import PurePosixPath

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

APP_NAME = "Google Colab Runtime Connector"
mcp = FastMCP(APP_NAME)
_jobs, _pending = {}, deque()
_lock = threading.Lock()
_agent = {"id": None, "last_seen": 0.0}
WAIT_SECONDS = 150


def _token():
    token = os.getenv("CONNECTOR_TOKEN", "").strip()
    if not token:
        raise RuntimeError("CONNECTOR_TOKEN is missing in Render environment.")
    return token


def _authorized(request):
    supplied = request.headers.get("authorization", "")
    return secrets.compare_digest(supplied, "Bearer " + _token())


def _submit(action, args):
    job_id = uuid.uuid4().hex
    event = threading.Event()
    job = {"id": job_id, "action": action, "args": args, "event": event, "result": None}
    with _lock:
        if not _agent["last_seen"] or time.time() - _agent["last_seen"] > 45:
            raise RuntimeError("No Colab runtime is connected. Run the connector agent cell in Colab.")
        _jobs[job_id] = job
        _pending.append(job_id)
    if not event.wait(WAIT_SECONDS):
        with _lock:
            _jobs.pop(job_id, None)
        raise TimeoutError("Colab agent did not respond within 150 seconds. Check that its setup cell is running.")
    with _lock:
        _jobs.pop(job_id, None)
    result = job["result"] or {}
    if not result.get("ok"):
        raise RuntimeError(result.get("error", "Colab operation failed"))
    return result.get("data", {})


@mcp.tool()
def colab_status() -> dict:
    """Check whether a Colab runtime bridge is connected."""
    with _lock:
        age = time.time() - _agent["last_seen"] if _agent["last_seen"] else None
        return {"connected": bool(age is not None and age < 45), "agent_id": _agent["id"], "last_seen_seconds_ago": round(age, 1) if age is not None else None}


@mcp.tool()
def list_notebooks(folder: str = "") -> dict:
    """List .ipynb files in the connected runtime's mounted Google Drive. Folder is relative to MyDrive."""
    return _submit("list_notebooks", {"folder": folder})


@mcp.tool()
def read_notebook(path: str) -> dict:
    """Read a notebook JSON document from mounted Google Drive. Path is relative to MyDrive."""
    return _submit("read_notebook", {"path": path})


@mcp.tool()
def create_notebook(path: str, title: str = "New notebook") -> dict:
    """Create an nbformat 4 notebook in mounted Google Drive. Path is relative to MyDrive and must end in .ipynb."""
    return _submit("create_notebook", {"path": path, "title": title})


@mcp.tool()
def update_notebook(path: str, notebook_json: str) -> dict:
    """Replace notebook cells and metadata using complete nbformat 4 JSON."""
    notebook = json.loads(notebook_json)
    if not isinstance(notebook, dict) or notebook.get("nbformat") != 4 or not isinstance(notebook.get("cells"), list):
        raise ValueError("Only valid nbformat 4 notebook JSON is accepted.")
    return _submit("update_notebook", {"path": path, "notebook": notebook})


@mcp.tool()
def rename_notebook(path: str, new_path: str) -> dict:
    """Rename or move a notebook within mounted Google Drive. Paths are relative to MyDrive."""
    return _submit("rename_notebook", {"path": path, "new_path": new_path})


@mcp.tool()
def duplicate_notebook(path: str, new_path: str) -> dict:
    """Duplicate a notebook within mounted Google Drive."""
    return _submit("duplicate_notebook", {"path": path, "new_path": new_path})


@mcp.tool()
def delete_notebook(path: str) -> dict:
    """Permanently delete a notebook from mounted Google Drive. Use only after confirming the exact path."""
    return _submit("delete_notebook", {"path": path})


@mcp.custom_route("/", methods=["GET"])
async def home(request: Request):
    return PlainTextResponse("Google Colab Runtime Connector is running. Run the agent setup cell in an active Colab notebook.")


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request):
    with _lock:
        connected = bool(_agent["last_seen"] and time.time() - _agent["last_seen"] < 45)
    return JSONResponse({"status": "ok", "service": APP_NAME, "colab_connected": connected, "token_configured": bool(os.getenv("CONNECTOR_TOKEN"))})


@mcp.custom_route("/bridge/register", methods=["POST"])
async def register(request: Request):
    if not _authorized(request):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    data = await request.json()
    agent_id = str(data.get("agent_id", ""))[:100]
    if not agent_id:
        return JSONResponse({"error": "agent_id required"}, status_code=400)
    with _lock:
        _agent.update({"id": agent_id, "last_seen": time.time()})
    return JSONResponse({"ok": True, "agent_id": agent_id})


@mcp.custom_route("/bridge/poll", methods=["POST"])
async def poll(request: Request):
    if not _authorized(request):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    data = await request.json()
    with _lock:
        if str(data.get("agent_id", "")) != _agent["id"]:
            return JSONResponse({"error": "Agent is not registered"}, status_code=403)
        _agent["last_seen"] = time.time()
        while _pending:
            job_id = _pending.popleft()
            job = _jobs.get(job_id)
            if job:
                return JSONResponse({"job": {"id": job_id, "action": job["action"], "args": job["args"]}})
    return JSONResponse({"job": None})


@mcp.custom_route("/bridge/result", methods=["POST"])
async def result(request: Request):
    if not _authorized(request):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    data = await request.json()
    with _lock:
        if str(data.get("agent_id", "")) != _agent["id"]:
            return JSONResponse({"error": "Agent is not registered"}, status_code=403)
        job = _jobs.get(str(data.get("job_id", "")))
        if not job:
            return JSONResponse({"error": "Job expired or unknown"}, status_code=404)
        job["result"] = {"ok": bool(data.get("ok")), "data": data.get("data", {}), "error": str(data.get("error", ""))[:3000]}
        job["event"].set()
    return JSONResponse({"accepted": True})


mcp_app = mcp.streamable_http_app()


class AuthGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            from urllib.parse import parse_qs
            query = parse_qs(scope.get("query_string", b"").decode())
            supplied = (query.get("key") or [""])[0]
            headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
            authorization = headers.get("authorization", "")
            if authorization.lower().startswith("bearer "):
                supplied = authorization[7:].strip()
            expected = os.getenv("MCP_ACCESS_KEY", "").strip()
            if not expected or not secrets.compare_digest(supplied, expected):
                response = JSONResponse({"error": "Unauthorized"}, status_code=401)
                await response(scope, receive, send)
                return
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            # Render terminates TLS at its trusted proxy. Normalize the forwarded
            # Host for the SDK's loopback-only default host guard after key validation.
            headers = [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"host"]
            headers.append((b"host", b"localhost:8000"))
            scope = dict(scope)
            scope["headers"] = headers
        await self.app(scope, receive, send)


app = AuthGate(mcp_app)
