import json
import os
import secrets
import urllib.error
import urllib.request

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

APP_NAME = "Google Drive Notebook Connector"
mcp = FastMCP(APP_NAME)


def _drive_config():
    url = os.getenv("DRIVE_SCRIPT_URL", "").strip()
    secret = os.getenv("DRIVE_SCRIPT_SECRET", "").strip()
    if not url or not secret:
        raise RuntimeError("Drive connector is not configured. Deploy the Apps Script web app, then set DRIVE_SCRIPT_URL and DRIVE_SCRIPT_SECRET in Render.")
    return url, secret


def _submit(action, args=None):
    url, secret = _drive_config()
    payload = json.dumps({"secret": secret, "action": action, "args": args or {}}).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1500]
        raise RuntimeError(f"Google Apps Script returned HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Could not reach the Google Drive Apps Script: {exc}") from exc
    if not result.get("ok"):
        raise RuntimeError(result.get("error", "Google Drive operation failed"))
    return result.get("data", {})


@mcp.tool()
def colab_status() -> dict:
    """Check whether the persistent Google Drive connector is configured and reachable."""
    return _submit("status", {})


@mcp.tool()
def list_notebooks(folder: str = "") -> dict:
    """List .ipynb files in Google Drive. Folder is relative to My Drive; empty means all of My Drive."""
    return _submit("list_notebooks", {"folder": folder})


@mcp.tool()
def read_notebook(path: str) -> dict:
    """Read a notebook JSON document from Google Drive. Path is relative to My Drive."""
    return _submit("read_notebook", {"path": path})


@mcp.tool()
def create_notebook(path: str, title: str = "New notebook") -> dict:
    """Create an nbformat 4 notebook in Google Drive. Path is relative to My Drive and must end in .ipynb."""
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
    """Rename or move a notebook within Google Drive. Paths are relative to My Drive."""
    return _submit("rename_notebook", {"path": path, "new_path": new_path})


@mcp.tool()
def duplicate_notebook(path: str, new_path: str) -> dict:
    """Duplicate a notebook within Google Drive. Paths are relative to My Drive."""
    return _submit("duplicate_notebook", {"path": path, "new_path": new_path})


@mcp.tool()
def delete_notebook(path: str) -> dict:
    """Move the named notebook to Google Drive trash. Confirm the exact path before using."""
    return _submit("delete_notebook", {"path": path})


@mcp.custom_route("/", methods=["GET"])
async def home(request: Request):
    return PlainTextResponse("Google Drive Notebook Connector is running. Configure the Apps Script URL and secret in Render.")


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request):
    configured = bool(os.getenv("DRIVE_SCRIPT_URL") and os.getenv("DRIVE_SCRIPT_SECRET"))
    return JSONResponse({"status": "ok", "service": APP_NAME, "drive_script_configured": configured})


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
            headers_list = [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"host"]
            headers_list.append((b"host", b"localhost:8000"))
            scope = dict(scope)
            scope["headers"] = headers_list
        await self.app(scope, receive, send)


app = AuthGate(mcp_app)
