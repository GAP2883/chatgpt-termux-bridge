import os, sqlite3, time, uuid, asyncio, re
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BRIDGE_API_KEY = os.environ.get("BRIDGE_API_KEY", "")
DEVICE_TOKEN = os.environ.get("DEVICE_TOKEN", "")
DB_PATH = os.environ.get("DB_PATH", "bridge.db")
DASHBOARD_FILE = Path(__file__).with_name("dashboard.html")

mcp = FastMCP(
    "ChatGPT Termux Bridge",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "chatgpt-termux-bridge-hyil.onrender.com",
            "chatgpt-termux-bridge-hyil.onrender.com:*"
        ],
        allowed_origins=[]
    )
)

@asynccontextmanager
async def lifespan(app):
    init_db()
    async with mcp.session_manager.run():
        yield

app = FastAPI(
    title="ChatGPT Termux Bridge",
    version="0.4.0",
    description="Allowlisted command relay. No arbitrary shell execution.",
    lifespan=lifespan
)

def require_config():
    if not BRIDGE_API_KEY or not DEVICE_TOKEN:
        raise HTTPException(503, "Server secrets are not configured")

def auth_chat(x_bridge_key: str | None):
    require_config()
    if not x_bridge_key or x_bridge_key != BRIDGE_API_KEY:
        raise HTTPException(401, "Invalid bridge key")

def auth_device(x_device_token: str | None):
    require_config()
    if not x_device_token or x_device_token != DEVICE_TOKEN:
        raise HTTPException(401, "Invalid device token")

@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, action TEXT NOT NULL, status TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL, result TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS supervisor_jobs (
            id TEXT PRIMARY KEY, action TEXT NOT NULL, status TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL, result TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS fce_storyboards (
            id TEXT PRIMARY KEY, project_slug TEXT NOT NULL, payload TEXT NOT NULL,
            status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL
        )""")

@app.get("/")
@app.get("/dashboard")
def dashboard():
    if not DASHBOARD_FILE.exists():
        raise HTTPException(404, "Dashboard file is missing")
    return FileResponse(DASHBOARD_FILE, media_type="text/html")



async def request_device_action(action, timeout=90):
    now = time.time()
    job_id = str(uuid.uuid4())

    with db() as con:
        con.execute(
            "INSERT INTO jobs VALUES (?, ?, 'queued', ?, ?, NULL)",
            (job_id, action, now, now)
        )

    deadline = time.time() + timeout
    while time.time() < deadline:
        with db() as con:
            row = con.execute(
                "SELECT status, result FROM jobs WHERE id=?",
                (job_id,)
            ).fetchone()

        if row and row["status"] in ("completed", "failed"):
            return f"Status: {row['status']}\nResult: {row['result'] or ''}"

        await asyncio.sleep(1)

    return "The phone has not responded yet. Please try again."

async def request_supervisor_action(action, timeout=30):
    now = time.time()
    job_id = str(uuid.uuid4())
    with db() as con:
        con.execute("INSERT INTO supervisor_jobs VALUES (?, ?, 'queued', ?, ?, NULL)",
                    (job_id, action, now, now))
    deadline = time.time() + timeout
    while time.time() < deadline:
        with db() as con:
            row = con.execute("SELECT status, result FROM supervisor_jobs WHERE id=?",
                              (job_id,)).fetchone()
        if row and row["status"] in ("completed", "failed"):
            return f"Status: {row['status']}\nResult: {row['result'] or ''}"
        await asyncio.sleep(1)
    return "The phone supervisor has not responded yet. Ensure bridge_supervisor.py is running."

@mcp.tool()
async def bridge_agent_status() -> str:
    """Check whether the Termux Bridge agent is running on the paired Android phone."""
    return await request_supervisor_action("status")

@mcp.tool()
async def bridge_agent_start() -> str:
    """Start the Termux Bridge agent on the paired Android phone."""
    return await request_supervisor_action("start")

@mcp.tool()
async def bridge_agent_stop() -> str:
    """Stop the Termux Bridge agent while keeping its supervisor available."""
    return await request_supervisor_action("stop")

@mcp.tool()
async def bridge_agent_restart() -> str:
    """Restart the Termux Bridge agent on the paired Android phone."""
    return await request_supervisor_action("restart", timeout=45)

@mcp.tool()
async def bridge_agent_update() -> str:
    """Safely fast-forward the fixed ~/chatgpt-bridge checkout to origin/master. Refuses tracked local changes, preserves untracked files, verifies agent.py syntax, and does not restart the running agent."""
    return await request_device_action("bridge_agent_update", timeout=300)


@mcp.tool()
async def notebooklm_android_status() -> str:
    """Read ADB connection, Android version/model, and whether the fixed NotebookLM app package is installed."""
    return await request_device_action("notebooklm_android_status", timeout=35)

@mcp.tool()
async def notebooklm_open() -> str:
    """Open the installed NotebookLM Android app using its fixed package identifier."""
    return await request_device_action("notebooklm_open", timeout=30)

@mcp.tool()
async def notebooklm_screen_dump() -> str:
    """Read the current Android accessibility/UIAutomator hierarchy as text; does not tap or type."""
    return await request_device_action("notebooklm_screen_dump", timeout=40)

@mcp.tool()
async def notebooklm_screenshot() -> str:
    """Capture the Android screen and save it to ~/notebooklm-video-automation/output/notebooklm-screen.png on the phone."""
    return await request_device_action("notebooklm_screenshot", timeout=45)

@mcp.tool()
async def notebooklm_back() -> str:
    """Send the Android Back key to the paired device."""
    return await request_device_action("notebooklm_back", timeout=20)

@mcp.tool()
async def notebooklm_tap_text(target: str) -> str:
    """Tap a visible NotebookLM UI control matching the supplied text or content label."""
    import base64
    target = (target or "").strip()
    if not target or len(target) > 160:
        return "Target must contain 1-160 characters."
    encoded = base64.urlsafe_b64encode(target.encode("utf-8")).decode("ascii").rstrip("=")
    return await request_device_action("notebooklm_tap_text:" + encoded, timeout=30)

@mcp.tool()
async def notebooklm_type_text(text: str) -> str:
    """Enter text into the currently focused editable NotebookLM field."""
    import base64
    if len(text or "") > 4000:
        return "Text input is limited to 4000 characters."
    encoded = base64.urlsafe_b64encode((text or "").encode("utf-8")).decode("ascii").rstrip("=")
    return await request_device_action("notebooklm_type_text:" + encoded, timeout=30)

@mcp.tool()
async def notebooklm_scroll() -> str:
    """Scroll the visible NotebookLM screen forward by one page."""
    return await request_device_action("notebooklm_scroll", timeout=25)

@mcp.tool()
async def battery_status() -> str:
    """Read the paired Android phone's battery status."""
    return await request_device_action("battery_status")

@mcp.tool()
async def thermal_status() -> str:
    """Read Android thermal-zone temperatures from fixed sysfs paths. Read-only; distinguishes CPU-labelled sensors from SoC, GPU and battery sensors and never writes to device thermal controls."""
    return await request_device_action("thermal_status", timeout=20)

@mcp.tool()
async def device_time() -> str:
    """Read the paired Android phone's current date and time."""
    return await request_device_action("device_time")


@mcp.tool()
async def octop_setup() -> str:
    """Install the pinned Octop v1.0.3b12 release in Debian PRoot on the paired phone. Uses a fixed installation procedure; does not accept shell commands or modify Freefall."""
    return await request_device_action("octop_setup", timeout=2400)


@mcp.tool()
async def octop_models_list() -> str:
    """List Octop's enabled chat models and the current preferred model. Read-only; credentials are never returned."""
    return await request_device_action("octop_models_list", timeout=60)


@mcp.tool()
async def octop_model_set(model_ref: str) -> str:
    """Set the Octop dashboard user's preferred chat model using an exact provider/model reference from octop_models_list. Preserves provider credentials and other preferences."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}/[A-Za-z0-9_.:@+-]{1,120}", model_ref or ""):
        return "Invalid model reference. Use an exact provider/model reference returned by octop_models_list."
    return await request_device_action("octop_model_set:" + model_ref, timeout=60)


@mcp.tool()
async def octop_provider_diagnostic() -> str:
    """Inspect Octop's installed provider-test implementation in Debian PRoot. Read-only; does not display credentials or modify configuration."""
    return await request_device_action("octop_provider_diagnostic", timeout=120)


@mcp.tool()
async def octop_http_probe() -> str:
    """Check the running Octop local HTTP server through a lightweight Android bridge action; no credentials or chat data are accessed."""
    return await request_device_action("octop_http_probe", timeout=45)


@mcp.tool()
async def octop_chat_test() -> str:
    """Quickly inspect only known Octop chat source files without importing Octop or scanning the package; read-only and does not expose credentials."""
    return await request_device_action("octop_chat_test", timeout=120)


@mcp.tool()
async def octop_init_help() -> str:
    """Show the supported Octop initialization options on the paired phone."""
    return await request_device_action("octop_init_help", timeout=120)




@mcp.tool()
async def freefall_repo_inspect() -> str:
    """Read-only inspection of the fixed ~/Freefall-Brain clone: Git status, commit, Python version, and pyproject dependency metadata. No files are modified and no shell input is accepted."""
    return await request_device_action("freefall_repo_inspect", timeout=35)


@mcp.tool()
async def mobile_render_health() -> str:
    """Read the health endpoint of My Mobile Render Cloud on the paired phone."""
    return await request_device_action("mobile_render_health", timeout=20)


@mcp.tool()
async def mobile_render_services() -> str:
    """List only services configured in ~/my-mobile-render-cloud/config/services.json."""
    return await request_device_action("mobile_render_services", timeout=20)


@mcp.tool()
async def mobile_render_diagnostics() -> str:
    """Read My Mobile Render Cloud health and configured service status."""
    return await request_device_action("mobile_render_diagnostics", timeout=20)


@mcp.tool()
async def mobile_render_start(service_name: str) -> str:
    """Start a configured My Mobile Render Cloud service by exact service name."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", service_name or ""):
        return "Invalid service name."
    return await request_device_action("mobile_render_start:" + service_name, timeout=25)


@mcp.tool()
async def mobile_render_stop(service_name: str) -> str:
    """Stop a configured My Mobile Render Cloud service by exact service name."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", service_name or ""):
        return "Invalid service name."
    return await request_device_action("mobile_render_stop:" + service_name, timeout=25)


@mcp.tool()
async def mobile_render_restart(service_name: str) -> str:
    """Restart a configured My Mobile Render Cloud service by exact service name."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", service_name or ""):
        return "Invalid service name."
    return await request_device_action("mobile_render_restart:" + service_name, timeout=35)


@mcp.tool()
async def mobile_render_logs(service_name: str) -> str:
    """Read the last 100 lines for a configured My Mobile Render Cloud service."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", service_name or ""):
        return "Invalid service name."
    return await request_device_action("mobile_render_logs:" + service_name, timeout=20)


@mcp.tool()
async def bootstrap_freefall_android() -> str:
    """Create the fixed Freefall Android MVP scaffold under ~/Freefall-Android-Work/android. Refuses to overwrite existing files."""
    return await request_device_action("freefall_android_bootstrap")


@mcp.tool()
async def fce_v5_v8_phone_validate() -> str:
    """Fetch FCE v5-v8 into a separate fixed Git worktree on the paired phone, then run compile/tests and inspect FFmpeg qtrle support. Does not modify the active FCE checkout or render video."""
    return await request_device_action("fce_v5_v8_phone_validate", timeout=600)


@mcp.tool()
async def git_status() -> str:
    """Safely inspect Git status of the Termux Bridge project."""
    return await request_device_action("git_status")

@mcp.tool()
async def fce_video_inspect() -> str:
    """Read-only metadata and full decode check for exports/devotional-motion-test.mp4 on the paired phone. Does not render or modify files."""
    return await request_device_action("fce_video_inspect", timeout=240)


@mcp.tool()
async def fce_media_review() -> str:
    """Read-only six-frame contact sheet plus audio level, silence, and stream-timing diagnostics for the fixed devotional-motion-test.mp4. No media is modified."""
    return await request_device_action("fce_media_review", timeout=240)


@mcp.tool()
async def fce_repo_render_preview() -> str:
    """Render the fixed light-preview storyboard in ~/Freefall-Cinematic-Engine-Repo. Runs tests and FCE doctor first, enforces thermal/RAM/storage gates, refuses overwrites, and copies to Movies/Freefall when available."""
    return await request_device_action("fce_repo_render_preview", timeout=2400)


@mcp.tool()
async def fce_repo_render_cinematic_preview() -> str:
    """Render the updated cinematic light-preview storyboard to exports/devotional-cinematic-v2.mp4 on the paired phone. Runs full tests and FCE doctor, enforces thermal/RAM/storage gates, verifies the MP4 decode, and never overwrites existing exports."""
    return await request_device_action("fce_repo_render_cinematic_preview", timeout=2400)


@mcp.tool()
async def fce_repo_render_cinematic_preview_v3() -> str:
    """Render a separate v3 cinematic preview to exports/devotional-cinematic-v3.mp4 on the paired phone. Runs the full test suite and FCE doctor, enforces thermal/RAM/storage safety gates, verifies the MP4 full decode, and refuses to overwrite existing files."""
    return await request_device_action("fce_repo_render_cinematic_preview_v3", timeout=2400)


@mcp.tool()
async def fce_sample_video() -> str:
    """Create a 10-second code-generated devotional sample entirely on the paired phone.
    Builds procedural scene images locally, applies FCE safety checks, renders H.264 with
    FFmpeg, and verifies the MP4. No cloud image/video generation or arbitrary shell input."""
    return await request_device_action("fce_sample_video", timeout=900)


@mcp.tool()
async def fce_production_preview() -> str:
    """Create a bounded multi-shot devotional preview on the paired phone with procedural scene plates, Hindi dialogue TTS, synthesized ambience, and audio/video verification. Uses a fixed project/storyboard and FCE safety checks; no arbitrary shell input."""
    return await request_device_action("fce_production_preview", timeout=1800)


@mcp.tool()
async def fce_phone_doctor() -> str:
    """Run the fixed, read-only FCE doctor on ~/Freefall-Cinematic-Engine. Reports dependencies and phone resources; does not render or modify project files."""
    return await request_device_action("fce_doctor", timeout=45)


@mcp.tool()
async def fce_storyboard_send(project_slug: str, storyboard_json: str) -> str:
    """Securely transfer a director-authored FCE storyboard JSON to the fixed ~/Freefall-Cinematic-Engine/projects/<project_slug> folder. The phone validates it with fce-storyboard before reporting success. Refuses unsafe project names and oversized or malformed storyboards; never overwrites files."""
    import json as _json
    import re as _re

    if not _re.fullmatch(r"[A-Za-z0-9_-]{1,48}", project_slug or ""):
        return "Invalid project slug. Use 1-48 letters, digits, underscores or hyphens."
    if not isinstance(storyboard_json, str) or len(storyboard_json.encode("utf-8")) > 512000:
        return "Storyboard payload exceeds the 512 KB limit."
    try:
        plan = _json.loads(storyboard_json)
    except Exception as exc:
        return f"Storyboard JSON is invalid: {str(exc)[:200]}"
    if not isinstance(plan, dict) or plan.get("schema_version") != "fce.storyboard.v1":
        return "Unsupported storyboard schema; expected fce.storyboard.v1."
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not scenes or len(scenes) > 100:
        return "Storyboard must contain 1-100 scenes."
    shots = sum(len(scene.get("shots", [])) for scene in scenes if isinstance(scene, dict) and isinstance(scene.get("shots", []), list))
    if shots < 1 or shots > 500:
        return "Storyboard must contain 1-500 shots."
    payload_id = uuid.uuid4().hex
    now = time.time()
    action = "fce_storyboard_import:" + payload_id
    with db() as con:
        con.execute(
            "INSERT INTO fce_storyboards VALUES (?, ?, ?, 'queued', ?, ?)",
            (payload_id, project_slug, storyboard_json, now, now)
        )
        con.execute(
            "INSERT INTO jobs VALUES (?, ?, 'queued', ?, ?, NULL)",
            (str(uuid.uuid4()), action, now, now)
        )
        job_row = con.execute("SELECT id FROM jobs WHERE action=? AND created=?", (action, now)).fetchone()
    if not job_row:
        return "Storyboard was stored but the phone job could not be queued."
    job_id = job_row["id"]
    deadline = time.time() + 180
    while time.time() < deadline:
        with db() as con:
            row = con.execute("SELECT status, result FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row and row["status"] in ("completed", "failed"):
            return f"Phone import status: {row['status']}\n{row['result'] or ''}"
        await asyncio.sleep(1)
    return f"Storyboard queued (transfer id {payload_id}), but the phone has not responded yet. Keep the Termux agent running and check bridge status."

@mcp.tool()
async def termux_shell(command: str, timeout: int = 120) -> str:
    """Execute a command in the paired phone's Termux shell as the normal app user. Supports file changes, package installation, Git, builds and deployments; never root. Timeout 1-1800 seconds; output is capped."""
    import base64 as _base64
    import json as _json
    if not isinstance(command, str) or not command.strip() or len(command) > 8000:
        return "Command must be 1-8000 characters."
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 1800:
        return "Timeout must be between 1 and 1800 seconds."
    payload = _base64.urlsafe_b64encode(_json.dumps({"command": command, "timeout": timeout}).encode("utf-8")).decode("ascii").rstrip("=")
    if len(payload) > 12000:
        return "Encoded command is too large."
    return await request_device_action("termux_shell:" + payload, timeout=timeout + 30)


@mcp.tool()
async def run_approved_task(task: Literal["storage_summary", "notify_test", "octop_init_help", "octop_provider_diagnostic"]) -> str:
    """Run one explicitly approved Termux task: storage_summary, notify_test, show Octop initialization help, or inspect Octop provider code in Debian PRoot. No arbitrary shell commands are accepted."""
    return await request_device_action(task)


@mcp.tool()
async def fce_share_v4_image() -> str:
    """Upload the fixed V4 environment PNG from the paired phone and return a temporary view link (8 MB maximum, 24-hour retention)."""
    return await request_device_action("fce_share_v4_image", timeout=150)


@mcp.tool()
async def fce_share_v5_image() -> str:
    """Upload the fixed V5 hybrid environment PNG from the paired phone and return a temporary view link (8 MB maximum, 24-hour retention)."""
    return await request_device_action("fce_share_v5_image", timeout=150)


@mcp.tool()
async def fce_share_v6_image() -> str:
    """Upload the fixed V6 photograph-first environment PNG from the paired phone."""
    return await request_device_action("fce_share_v6_image", timeout=150)


@mcp.tool()
async def fce_share_v7_image() -> str:
    """Upload the fixed V7 original-procedural PNG from the paired phone (8 MB maximum, 24-hour retention)."""
    return await request_device_action("fce_share_v7_image", timeout=150)


@mcp.tool()
async def fce_share_v8_image() -> str:
    """Upload the fixed V8 geometry-lab PNG from the paired phone."""
    return await request_device_action("fce_share_v8_image", timeout=150)


@mcp.tool()
async def fce_get_latest_v8_image():
    """Return the uploaded V8 geometry-lab PNG for visual inspection."""
    from mcp.server.fastmcp.utilities.types import Image
    path = MEDIA_DIR / "fce-v8-latest.png"
    try:
        stat = path.stat()
        if stat.st_size <= 0 or stat.st_size > MEDIA_MAX_BYTES or time.time() - stat.st_mtime > 24 * 60 * 60:
            path.unlink(missing_ok=True)
            return "No valid, unexpired V8 image. Run fce_share_v8_image first."
        data = path.read_bytes()
    except OSError:
        return "No V8 image uploaded. Run fce_share_v8_image first."
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "Uploaded V8 image failed PNG validation."
    return Image(data=data, format="png")


@mcp.tool()
async def fce_get_latest_v7_image():
    """Return the exact uploaded V7 original-procedural PNG from the paired phone for visual inspection."""
    from mcp.server.fastmcp.utilities.types import Image
    path = MEDIA_DIR / "fce-v7-latest.png"
    try:
        stat = path.stat()
        if stat.st_size <= 0 or stat.st_size > MEDIA_MAX_BYTES or time.time() - stat.st_mtime > 24 * 60 * 60:
            path.unlink(missing_ok=True)
            return "No valid, unexpired V7 image was uploaded. Run fce_share_v7_image first."
        data = path.read_bytes()
    except OSError:
        return "No V7 image was uploaded. Run fce_share_v7_image first."
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "The uploaded V7 image failed PNG validation. Upload it again."
    return Image(data=data, format="png")


@mcp.tool()
async def fce_get_latest_v4_image():
    """Return the most recently uploaded FCE V4 PNG directly as MCP image content so ChatGPT can inspect it. Only reads validated PNGs from the bridge media directory; maximum 8 MB and 24-hour age limit."""
    from mcp.server.fastmcp.utilities.types import Image
    now = time.time()
    candidates = []
    if MEDIA_DIR.is_dir():
        for path in MEDIA_DIR.glob("*.png"):
            try:
                stat = path.stat()
                if stat.st_size <= 0 or stat.st_size > MEDIA_MAX_BYTES or now - stat.st_mtime > 24 * 60 * 60:
                    continue
                candidates.append((stat.st_mtime, path))
            except OSError:
                continue
    if not candidates:
        return "No valid, unexpired uploaded FCE PNG was found. Run fce_share_v4_image first."
    _, latest = max(candidates, key=lambda item: item[0])
    try:
        data = latest.read_bytes()
    except OSError:
        return "The latest uploaded image could not be read; upload it again."
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > MEDIA_MAX_BYTES:
        return "The latest uploaded file failed PNG validation; upload it again."
    return Image(data=data, format="png")


@mcp.tool()
async def fce_source_list() -> str:
    """List bounded, non-sensitive text source files in the fixed ~/Freefall-Cinematic-Engine project. Read-only; excludes environments, generated media, caches and secret-looking files."""
    return await request_device_action("fce_source_list", timeout=60)


@mcp.tool()
async def fce_source_read(path: str, offset: int = 0) -> str:
    """Read one bounded chunk (2,600 characters) from an allowlisted text source file under ~/Freefall-Cinematic-Engine. Use fce_source_list first; no arbitrary filesystem access."""
    import base64
    import re
    from pathlib import PurePosixPath
    if not isinstance(path, str) or len(path) > 400 or not path or "\\" in path:
        return "Invalid relative FCE source path."
    rel = PurePosixPath(path)
    if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts):
        return "Unsafe relative FCE source path."
    allowed = {".py", ".toml", ".md", ".json", ".txt", ".yml", ".yaml", ".ini", ".cfg"}
    excluded = {".git", ".venv", "__pycache__", "exports", "output", "outputs", "logs", "cache", ".pytest_cache", "node_modules"}
    if rel.suffix.lower() not in allowed or any(part in excluded or (part.startswith(".") and part != ".github") for part in rel.parts):
        return "Path is outside the FCE source allowlist."
    if any(token in rel.name.lower() for token in ("secret", "token", "credential", "password", ".env")):
        return "Sensitive-looking filenames cannot be exported."
    if not isinstance(offset, int) or offset < 0 or offset > 99999999:
        return "Invalid source character offset."
    encoded = base64.urlsafe_b64encode(path.encode("utf-8")).decode("ascii").rstrip("=")
    return await request_device_action(f"fce_source_read:{encoded}:{offset}", timeout=60)


class JobRequest(BaseModel):
    action: str = Field(..., max_length=16500, pattern="^(bridge_agent_update|fce_share_v4_image|fce_share_v5_image|fce_share_v6_image|fce_share_v7_image|fce_share_v8_image|battery_status|thermal_status|device_time|storage_summary|notify_test|git_status|freefall_android_bootstrap|octop_setup|octop_init_help|octop_provider_diagnostic|octop_chat_test|octop_http_probe|octop_models_list|octop_model_set:[A-Za-z0-9_.:-]{1,120}/[A-Za-z0-9_.:@+-]{1,120}|mobile_render_(health|services|diagnostics)|mobile_render_(start|stop|restart|logs):[A-Za-z0-9_-]{1,40}|freefall_repo_inspect|fce_v5_v8_phone_validate|notebooklm_android_status|notebooklm_open|notebooklm_screen_dump|notebooklm_screenshot|notebooklm_back|fce_sample_video|fce_production_preview|fce_repo_render_preview|fce_repo_render_cinematic_preview|fce_repo_render_cinematic_preview_v3|fce_video_inspect|fce_media_review|fce_doctor|fce_storyboard_import:[0-9a-f]{32}|fce_source_list|fce_source_read:[A-Za-z0-9_-]{1,500}:(0|[1-9][0-9]{0,7})|termux_shell:[A-Za-z0-9_-]{1,12000})$")

@app.get("/health")
def health():
    return {"status": "ok", "service": "chatgpt-termux-bridge", "version": "0.4.0"}

@app.get("/v1/auth-check")
def auth_check(x_bridge_key: str | None = Header(default=None)):
    auth_chat(x_bridge_key)
    return {"authenticated": True}

@app.post("/v1/jobs")
def create_job(body: JobRequest, x_bridge_key: str | None = Header(default=None)):
    auth_chat(x_bridge_key)
    now = time.time()
    job_id = str(uuid.uuid4())
    with db() as con:
        con.execute("INSERT INTO jobs VALUES (?, ?, 'queued', ?, ?, NULL)",
                    (job_id, body.action, now, now))
    return {"job_id": job_id, "action": body.action, "status": "queued",
            "message": "Queued for the paired Termux device."}

@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str, x_bridge_key: str | None = Header(default=None)):
    auth_chat(x_bridge_key)
    with db() as con:
        row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Job not found")
    return dict(row)

class SupervisorJobResult(BaseModel):
    status: str = Field(..., pattern="^(completed|failed)$")
    result: str = Field("", max_length=240000)

@app.get("/supervisor/next")
def supervisor_next(x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    with db() as con:
        row = con.execute("SELECT * FROM supervisor_jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not row:
            return {"job": None}
        con.execute("UPDATE supervisor_jobs SET status='running', updated=? WHERE id=?",
                    (time.time(), row["id"]))
    return {"job": {"id": row["id"], "action": row["action"]}}

@app.post("/supervisor/jobs/{job_id}/result")
def finish_supervisor_job(job_id: str, body: SupervisorJobResult, x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    with db() as con:
        cur = con.execute("UPDATE supervisor_jobs SET status=?, result=?, updated=? WHERE id=? AND status='running'",
                          (body.status, body.result, time.time(), job_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Running supervisor job not found")
    return {"ok": True}

class SupervisorJobRequest(BaseModel):
    action: str = Field(..., pattern="^(status|start|stop|restart)$")

@app.post("/v1/supervisor/jobs")
def create_supervisor_job(body: SupervisorJobRequest, x_bridge_key: str | None = Header(default=None)):
    auth_chat(x_bridge_key)
    now = time.time()
    job_id = str(uuid.uuid4())
    with db() as con:
        con.execute("INSERT INTO supervisor_jobs VALUES (?, ?, 'queued', ?, ?, NULL)",
                    (job_id, body.action, now, now))
    return {"job_id": job_id, "action": body.action, "status": "queued"}

@app.get("/v1/supervisor/jobs/{job_id}")
def get_supervisor_job(job_id: str, x_bridge_key: str | None = Header(default=None)):
    auth_chat(x_bridge_key)
    with db() as con:
        row = con.execute("SELECT * FROM supervisor_jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Supervisor job not found")
    return dict(row)



@app.get("/device/fce/storyboards/{payload_id}")
def device_get_fce_storyboard(payload_id: str, x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    if not re.fullmatch(r"[0-9a-f]{32}", payload_id or ""):
        raise HTTPException(400, "Invalid storyboard transfer id")
    with db() as con:
        row = con.execute(
            "SELECT project_slug, payload, status FROM fce_storyboards WHERE id=?",
            (payload_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Storyboard payload not found")
        con.execute(
            "UPDATE fce_storyboards SET status='transferred', updated=? WHERE id=?",
            (time.time(), payload_id)
        )
    return {"project_slug": row["project_slug"], "storyboard_json": row["payload"]}


MEDIA_DIR = Path(os.environ.get("MEDIA_DIR", "/tmp/bridge_shared_media"))
MEDIA_MAX_BYTES = 8 * 1024 * 1024

@app.put("/device/fce/v7-image")
async def device_upload_fce_v7_image(request: Request, x_device_token: str | None = Header(default=None)):
    """Receive only the fixed V7 image from the authenticated paired phone."""
    auth_device(x_device_token)
    if request.headers.get("content-type", "").split(";")[0].lower() != "image/png":
        raise HTTPException(415, "Only PNG images are accepted")
    body = await request.body()
    if not body or len(body) > MEDIA_MAX_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 8 MB")
    if not body.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Invalid PNG signature")
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    destination = MEDIA_DIR / "fce-v7-latest.png"
    temporary = MEDIA_DIR / ("fce-v7-" + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_bytes(body)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return {"ok": True, "version": "V7", "bytes": len(body), "expires_in_hours": 24}

@app.put("/device/fce/v8-image")
async def device_upload_fce_v8_image(request: Request, x_device_token: str | None = Header(default=None)):
    """Receive the fixed V8 PNG from the authenticated paired phone."""
    auth_device(x_device_token)
    if request.headers.get("content-type", "").split(";")[0].lower() != "image/png":
        raise HTTPException(415, "Only PNG images are accepted")
    body = await request.body()
    if not body or len(body) > MEDIA_MAX_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 8 MB")
    if not body.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Invalid PNG signature")
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    destination = MEDIA_DIR / "fce-v8-latest.png"
    temporary = MEDIA_DIR / ("fce-v8-" + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_bytes(body)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return {"ok": True, "version": "V8", "bytes": len(body), "expires_in_hours": 24}

@app.put("/device/media/{media_id}")
async def device_upload_media(media_id: str, request: Request, x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    if not re.fullmatch(r"[0-9a-f]{32}", media_id or ""):
        raise HTTPException(400, "Invalid media id")
    if request.headers.get("content-type", "").split(";")[0].lower() != "image/png":
        raise HTTPException(415, "Only PNG images are accepted")
    body = await request.body()
    if not body or len(body) > MEDIA_MAX_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 8 MB")
    if not body.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Invalid PNG signature")
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    destination = MEDIA_DIR / (media_id + ".png")
    if destination.exists():
        raise HTTPException(409, "Media id already exists")
    destination.write_bytes(body)
    return {"ok": True, "url": "/media/" + media_id, "bytes": len(body)}

@app.get("/media/{media_id}")
def view_shared_media(media_id: str):
    if not re.fullmatch(r"[0-9a-f]{32}", media_id or ""):
        raise HTTPException(404, "Image not found")
    path = MEDIA_DIR / (media_id + ".png")
    if not path.is_file():
        raise HTTPException(404, "Image not found or expired")
    try:
        if time.time() - path.stat().st_mtime > 24 * 60 * 60:
            path.unlink(missing_ok=True)
            raise HTTPException(404, "Image link expired")
    except OSError:
        raise HTTPException(404, "Image not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control":"private, max-age=300"})

@app.get("/device/next")
def device_next(x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    with db() as con:
        row = con.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not row:
            return {"job": None}
        con.execute("UPDATE jobs SET status='running', updated=? WHERE id=?",
                    (time.time(), row["id"]))
    return {"job": {"id": row["id"], "action": row["action"]}}

class JobResult(BaseModel):
    status: str = Field(..., pattern="^(completed|failed)$")
    # FCE media-review contact sheets are base64 JPEGs; keep this aligned with SupervisorJobResult.
    result: str = Field("", max_length=240000)

@app.post("/device/jobs/{job_id}/result")
def finish_job(job_id: str, body: JobResult, x_device_token: str | None = Header(default=None)):
    auth_device(x_device_token)
    with db() as con:
        cur = con.execute("UPDATE jobs SET status=?, result=?, updated=? WHERE id=? AND status='running'",
                          (body.status, body.result, time.time(), job_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Running job not found")
    return {"ok": True}


# MCP endpoint. Only the Render hostname is allowed.
mcp_http_app = mcp.streamable_http_app()

# Secret URL protection for the public MCP endpoint.
MCP_PATH_SECRET = os.environ.get("MCP_PATH_SECRET", "")

class SecretPathGuard:
    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            expected = "/" + MCP_PATH_SECRET + "/mcp"
            if not MCP_PATH_SECRET or scope.get("path") != expected:
                from starlette.responses import PlainTextResponse
                response = PlainTextResponse("Not found", status_code=404)
                await response(scope, receive, send)
                return

            # Temporary diagnostic: record only the Origin authority (scheme + host),
            # never the request path, query, or bridge secret. This runs before MCP
            # transport-security middleware so rejected requests are observable.
            from urllib.parse import urlsplit
            request_headers = scope.get("headers", [])
            origin_raw = next((v.decode("latin-1") for k, v in request_headers if k.lower() == b"origin"), "")
            host_raw = next((v.decode("latin-1") for k, v in request_headers if k.lower() == b"host"), "")
            try:
                parsed_origin = urlsplit(origin_raw)
                origin_label = f"{parsed_origin.scheme}://{parsed_origin.netloc}" if parsed_origin.scheme and parsed_origin.netloc else ("<present-invalid>" if origin_raw else "<absent>")
            except Exception:
                origin_label = "<present-invalid>" if origin_raw else "<absent>"
            request_id = uuid.uuid4().hex[:12]
            started_at = time.monotonic()
            response_status = [None]

            print(f"MCP_ORIGIN_DIAGNOSTIC origin={origin_label!r} host={host_raw[:256]!r}", flush=True)

            scope = dict(scope)
            scope["path"] = "/mcp"
            scope["raw_path"] = b"/mcp"

            async def correlated_send(message):
                if message.get("type") == "http.response.start":
                    response_status[0] = message.get("status")
                await send(message)

            try:
                await self.application(scope, receive, correlated_send)
            finally:
                elapsed_ms = round((time.monotonic() - started_at) * 1000)
                print(
                    f"MCP_REQUEST_DIAGNOSTIC id={request_id} method={scope.get('method', '<unknown>')} "
                    f"status={response_status[0] if response_status[0] is not None else '<no-response>'} "
                    f"elapsed_ms={elapsed_ms}",
                    flush=True
                )
            return

        await self.application(scope, receive, send)

# Keep this last so existing FastAPI routes remain accessible.
app.mount("/", SecretPathGuard(mcp_http_app))