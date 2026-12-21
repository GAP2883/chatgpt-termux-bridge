import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from urllib.parse import urlencode, parse_qs

import requests
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, PlainTextResponse

APP_NAME = "Google Colab Connector"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE_API = "https://www.googleapis.com/drive/v3"
UPLOAD_API = "https://www.googleapis.com/upload/drive/v3"
COLAB_MIME = "application/vnd.google.colaboratory"
SCOPES = ["https://www.googleapis.com/auth/drive"]

mcp = FastMCP(APP_NAME)
_token_cache = {"access_token": None, "expires_at": 0}


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing Render environment variable: {name}")
    return value


def _oauth_config():
    return {
        "client_id": _required_env("GOOGLE_CLIENT_ID"),
        "client_secret": _required_env("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": _required_env("GOOGLE_REDIRECT_URI"),
    }


def _signed_state() -> str:
    nonce = secrets.token_urlsafe(24)
    secret = _required_env("APP_STATE_SECRET").encode()
    signature = hmac.new(secret, nonce.encode(), hashlib.sha256).hexdigest()
    return nonce + "." + signature


def _verify_state(state: str) -> bool:
    try:
        nonce, signature = state.rsplit(".", 1)
        secret = _required_env("APP_STATE_SECRET").encode()
        expected = hmac.new(secret, nonce.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)
    except Exception:
        return False


def _refresh_access_token() -> str:
    now = time.time()
    cached = _token_cache.get("access_token")
    if cached and now < _token_cache.get("expires_at", 0) - 60:
        return cached

    config = _oauth_config()
    refresh_token = _required_env("GOOGLE_REFRESH_TOKEN")
    response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    if response.status_code >= 400:
        raise RuntimeError("Google token refresh failed: " + response.text[:1000])
    payload = response.json()
    _token_cache["access_token"] = payload["access_token"]
    _token_cache["expires_at"] = now + int(payload.get("expires_in", 3600))
    return payload["access_token"]


def _drive(method: str, path: str, *, params=None, json_body=None, data=None, content_type=None):
    token = _refresh_access_token()
    headers = {"Authorization": "Bearer " + token}
    if content_type:
        headers["Content-Type"] = content_type
    url = DRIVE_API + path
    response = requests.request(
        method, url, headers=headers, params=params, json=json_body, data=data, timeout=60
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Google Drive API {response.status_code}: {response.text[:1500]}")
    if response.status_code == 204 or not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        return response.content


def _download_notebook(file_id: str):
    token = _refresh_access_token()
    response = requests.get(
        f"{DRIVE_API}/files/{file_id}",
        headers={"Authorization": "Bearer " + token},
        params={"alt": "media"},
        timeout=60,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Could not read notebook ({response.status_code}): {response.text[:1000]}")
    try:
        notebook = response.json()
    except ValueError as exc:
        raise RuntimeError("The selected Drive file is not valid notebook JSON.") from exc
    _validate_notebook(notebook)
    return notebook


def _validate_notebook(notebook):
    if not isinstance(notebook, dict):
        raise ValueError("Notebook must be a JSON object.")
    if not isinstance(notebook.get("cells"), list):
        raise ValueError("Notebook JSON must contain a cells array.")
    if int(notebook.get("nbformat", 0)) != 4:
        raise ValueError("Only Jupyter/Colab notebook format 4 is supported.")
    for cell in notebook["cells"]:
        if not isinstance(cell, dict) or cell.get("cell_type") not in ("code", "markdown", "raw"):
            raise ValueError("Notebook contains an unsupported cell.")
    return notebook


def _json_bytes(notebook):
    _validate_notebook(notebook)
    return json.dumps(notebook, ensure_ascii=False, indent=2).encode("utf-8")


def _get_metadata(file_id: str):
    return _drive(
        "GET", f"/files/{file_id}",
        params={"fields": "id,name,mimeType,modifiedTime,webViewLink,size,parents,trashed"},
    )


def _ensure_colab_file(file_id: str):
    meta = _get_metadata(file_id)
    if meta.get("trashed"):
        raise ValueError("This notebook is in the Drive trash.")
    if meta.get("mimeType") != COLAB_MIME and not str(meta.get("name", "")).lower().endswith(".ipynb"):
        raise ValueError("The selected file does not appear to be a Colab/Jupyter notebook.")
    return meta


def _upload_media(file_id: str, notebook):
    token = _refresh_access_token()
    response = requests.patch(
        f"{UPLOAD_API}/files/{file_id}",
        params={"uploadType": "media"},
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        data=_json_bytes(notebook),
        timeout=60,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Notebook save failed ({response.status_code}): {response.text[:1200]}")
    return response.json() if response.content else {}


@mcp.tool()
def list_notebooks(page_size: int = 50, page_token: str = "") -> dict:
    """List Colab notebooks in the connected Google Drive. Returns file IDs, names, modified times and Colab links."""
    page_size = max(1, min(int(page_size), 100))
    params = {
        "q": f"trashed = false and mimeType = '{COLAB_MIME}'",
        "pageSize": page_size,
        "orderBy": "modifiedTime desc",
        "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,webViewLink,size)",
    }
    if page_token:
        params["pageToken"] = page_token
    result = _drive("GET", "/files", params=params)
    files = result.get("files", [])
    for item in files:
        item["colab_url"] = "https://colab.research.google.com/drive/" + item["id"]
    return {"notebooks": files, "next_page_token": result.get("nextPageToken")}


@mcp.tool()
def read_notebook(file_id: str) -> dict:
    """Read the full JSON content of a Colab notebook by its Google Drive file ID."""
    metadata = _ensure_colab_file(file_id)
    notebook = _download_notebook(file_id)
    return {"metadata": metadata, "notebook": notebook}


@mcp.tool()
def create_notebook(name: str, notebook_json: str = "") -> dict:
    """Create a new blank Colab notebook, or create one from supplied nbformat-4 JSON."""
    safe_name = re.sub(r"[\\\\/:*?""<>|]", "-", name.strip()).strip(" .")
    if not safe_name:
        raise ValueError("Notebook name is required.")
    if not safe_name.lower().endswith(".ipynb"):
        safe_name += ".ipynb"
    if notebook_json.strip():
        notebook = _validate_notebook(json.loads(notebook_json))
    else:
        notebook = {
            "cells": [
                {"cell_type": "markdown", "metadata": {}, "source": ["# ", safe_name.rsplit(".", 1)[0], "\n", "\nCreated with Google Colab Connector."]},
                {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": ["print('Hello from Google Colab!')"]},
            ],
            "metadata": {"colab": {"name": safe_name}, "kernelspec": {"display_name": "Python 3", "name": "python3"}},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
    metadata = _drive("POST", "/files", json_body={"name": safe_name, "mimeType": COLAB_MIME})
    file_id = metadata["id"]
    _upload_media(file_id, notebook)
    return {"id": file_id, "name": safe_name, "colab_url": "https://colab.research.google.com/drive/" + file_id}


@mcp.tool()
def update_notebook(file_id: str, notebook_json: str, expected_modified_time: str = "") -> dict:
    """Replace a notebook's cells and metadata. Pass expected_modified_time from read_notebook to prevent overwriting newer edits."""
    metadata = _ensure_colab_file(file_id)
    current = metadata.get("modifiedTime", "")
    if expected_modified_time and current and expected_modified_time != current:
        raise RuntimeError(
            "Conflict: the Drive notebook changed after it was read. Read it again before saving. "
            f"Current modifiedTime: {current}"
        )
    notebook = _validate_notebook(json.loads(notebook_json))
    _upload_media(file_id, notebook)
    updated = _get_metadata(file_id)
    return {"saved": True, "metadata": updated, "colab_url": "https://colab.research.google.com/drive/" + file_id}


@mcp.tool()
def rename_notebook(file_id: str, new_name: str) -> dict:
    """Rename a Colab notebook without changing its cells."""
    _ensure_colab_file(file_id)
    name = re.sub(r"[\\\\/:*?""<>|]", "-", new_name.strip()).strip(" .")
    if not name:
        raise ValueError("New notebook name is required.")
    if not name.lower().endswith(".ipynb"):
        name += ".ipynb"
    result = _drive("PATCH", f"/files/{file_id}", json_body={"name": name},
                    params={"fields": "id,name,mimeType,modifiedTime,webViewLink"})
    result["colab_url"] = "https://colab.research.google.com/drive/" + file_id
    return result


@mcp.tool()
def duplicate_notebook(file_id: str, new_name: str) -> dict:
    """Duplicate a notebook into a new Drive file, preserving its cells and metadata."""
    original = _ensure_colab_file(file_id)
    notebook = _download_notebook(file_id)
    result = create_notebook(new_name or ("Copy of " + original.get("name", "Notebook")), json.dumps(notebook))
    return result


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request):
    return JSONResponse({
        "status": "ok",
        "service": APP_NAME,
        "google_configured": bool(
            os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")
            and os.getenv("GOOGLE_REDIRECT_URI")
        ),
        "google_authorized": bool(os.getenv("GOOGLE_REFRESH_TOKEN")),
        "mcp_token_configured": bool(os.getenv("MCP_URL_TOKEN")),
    })


@mcp.custom_route("/", methods=["GET"])
async def home(request: Request):
    google_ready = bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET") and os.getenv("GOOGLE_REDIRECT_URI"))
    refresh_ready = bool(os.getenv("GOOGLE_REFRESH_TOKEN"))
    redirect = os.getenv("GOOGLE_REDIRECT_URI", "")
    body = f"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{APP_NAME}</title><style>body{{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 18px;background:#10151e;color:#eef2f8}}
    .card{{background:#1b2533;padding:22px;border-radius:16px;margin:16px 0}}a,button{{color:#9dd6ff}}code{{overflow-wrap:anywhere}}
    .ok{{color:#8fe0ad}}.warn{{color:#ffd17b}}</style></head><body>
    <h1>Google Colab Connector</h1><p>Private MCP bridge for managing Colab notebooks in Google Drive.</p>
    <div class="card"><h2>Setup status</h2>
    <p>Google OAuth configuration: <b class="{'ok' if google_ready else 'warn'}">{'Configured' if google_ready else 'Not configured'}</b></p>
    <p>Google authorization: <b class="{'ok' if refresh_ready else 'warn'}">{'Connected' if refresh_ready else 'Not connected'}</b></p>
    <p>MCP endpoint: <code>/mcp?key=YOUR_MCP_URL_TOKEN</code></p>
    <p>OAuth callback URI to register in Google Cloud: <code>{html.escape(redirect or 'Set GOOGLE_REDIRECT_URI first')}</code></p>
    {'<p><a href="/auth/google/start">Connect Google Drive</a></p>' if google_ready else '<p>Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URI in Render environment variables.</p>'}
    </div><div class="card"><h2>Available actions</h2><ul><li>List notebooks</li><li>Read notebook JSON</li><li>Create notebook</li><li>Update/save notebook</li><li>Rename notebook</li><li>Duplicate notebook</li></ul></div>
    <p class="warn">This personal connector requests Google Drive access. Keep its endpoint and MCP URL token private.</p></body></html>"""
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


@mcp.custom_route("/auth/google/start", methods=["GET"])
async def google_start(request: Request):
    try:
        config = _oauth_config()
        state = _signed_state()
        params = {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return RedirectResponse(GOOGLE_AUTH_URL + "?" + urlencode(params), status_code=302)
    except Exception as exc:
        return PlainTextResponse(str(exc), status_code=503)


@mcp.custom_route("/auth/google/callback", methods=["GET"])
async def google_callback(request: Request):
    code = request.query_params.get("code", "")
    state = request.query_params.get("state", "")
    if not code or not _verify_state(state):
        return PlainTextResponse("OAuth state validation failed. Restart Google authorization.", status_code=400)
    try:
        config = _oauth_config()
        response = requests.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "redirect_uri": config["redirect_uri"],
                "grant_type": "authorization_code",
            },
            timeout=30,
        )
        if response.status_code >= 400:
            return PlainTextResponse("Google token exchange failed: " + response.text[:1200], status_code=400)
        payload = response.json()
        refresh = payload.get("refresh_token", "")
        if not refresh:
            return HTMLResponse(
                "<h2>Google did not return a refresh token</h2><p>Revoke this app's access in your Google Account, then retry with consent.</p>",
                status_code=400,
                headers={"Cache-Control": "no-store"},
            )
        safe_refresh = html.escape(refresh)
        page = f"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Google Drive connected</title></head><body style="font:16px system-ui;max-width:760px;margin:32px auto;padding:0 16px">
        <h1>Google authorization successful</h1>
        <p>Copy this refresh token into the Render environment variable <b>GOOGLE_REFRESH_TOKEN</b>.
        Treat it like a password. Do not send it in ChatGPT or share it with anyone.</p>
        <textarea id="token" style="width:100%;height:110px">{safe_refresh}</textarea>
        <p><button onclick="navigator.clipboard.writeText(document.getElementById('token').value)">Copy refresh token</button></p>
        <p>After saving the variable in Render, restart/redeploy the service. Then return to the connector home page.</p>
        </body></html>"""
        return HTMLResponse(page, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})
    except Exception as exc:
        return PlainTextResponse("OAuth callback error: " + str(exc), status_code=500)


mcp_app = mcp.streamable_http_app()


class MCPUrlKeyGuard:
    """Personal-use URL-key gate for ChatGPT's no-auth custom MCP connection."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            expected = os.getenv("MCP_URL_TOKEN", "")
            query = parse_qs(scope.get("query_string", b"").decode("utf-8", "ignore"))
            supplied = (query.get("key") or [""])[0]
            if not expected or not hmac.compare_digest(supplied, expected):
                response = JSONResponse({"error": "Unauthorized"}, status_code=401)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


app = MCPUrlKeyGuard(mcp_app)
