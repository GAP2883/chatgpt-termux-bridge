import os, time, subprocess, requests, json, shutil
from datetime import datetime

BASE = os.environ.get("BRIDGE_URL", "").rstrip("/")
TOKEN = os.environ.get("DEVICE_TOKEN", "")
POLL_SECONDS = 5

if not BASE.startswith("https://"):
    raise SystemExit("BRIDGE_URL must begin with https://")
if len(TOKEN) < 32:
    raise SystemExit("DEVICE_TOKEN must be a long random secret (at least 32 characters)")

HEADERS = {"X-Device-Token": TOKEN}
SESSION = requests.Session()

def run_api(args, timeout=15):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "Command failed")[:1000])
    return p.stdout.strip()

def notebooklm_companion(action, **payload):
    from pathlib import Path
    token_file = Path.home() / ".config" / "notebooklm-companion" / "token"
    if not token_file.is_file():
        raise RuntimeError("NotebookLM Companion token is missing. Install the companion app, copy its token, and save it at ~/.config/notebooklm-companion/token")
    token = token_file.read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise RuntimeError("NotebookLM Companion token file is invalid")
    body = {"action": action, **payload}
    try:
        response = requests.post(
            "http://127.0.0.1:8767/command",
            json=body,
            headers={"X-Companion-Token": token},
            timeout=25,
        )
    except requests.RequestException as exc:
        raise RuntimeError("NotebookLM Companion is not reachable. Open the companion app and enable its Accessibility Service: " + str(exc)[:300])
    if response.status_code != 200:
        try:
            detail = response.json().get("error", response.text)
        except Exception:
            detail = response.text
        raise RuntimeError("NotebookLM Companion error: " + str(detail)[:500])
    return response.json()


def execute(action):

    # Fixed read-only Freefall repository inspection. No user-supplied paths or commands.
    if action == "freefall_repo_inspect":
        from pathlib import Path
        import sys
        import tomllib

        home = Path.home().resolve()
        project = (home / "Freefall-Brain").resolve()
        if project != home / "Freefall-Brain" or not project.is_dir() or not (project / ".git").exists():
            raise RuntimeError("Expected Git repository ~/Freefall-Brain was not found")

        def fixed_git(args):
            result = subprocess.run(
                ["git", *args], cwd=str(project), capture_output=True,
                text=True, timeout=15, check=False
            )
            if result.returncode != 0:
                raise RuntimeError((result.stderr or result.stdout or "Git inspection failed")[:500])
            return result.stdout.strip()

        pyproject = project / "pyproject.toml"
        metadata = {}
        if pyproject.is_file():
            with pyproject.open("rb") as handle:
                data = tomllib.load(handle)
            project_data = data.get("project", {})
            if isinstance(project_data, dict):
                metadata = {
                    "package_name": project_data.get("name"),
                    "package_version": project_data.get("version"),
                    "requires_python": project_data.get("requires-python"),
                    "dependencies": project_data.get("dependencies", [])[:30]
                        if isinstance(project_data.get("dependencies", []), list) else [],
                }
        return json.dumps({
            "repository": "~/Freefall-Brain",
            "branch": fixed_git(["branch", "--show-current"]),
            "commit": fixed_git(["rev-parse", "--short", "HEAD"]),
            "git_status": fixed_git(["status", "--short", "--branch"]),
            "python_version": sys.version.split()[0],
            "pyproject": metadata,
            "read_only": True,
        }, ensure_ascii=False, indent=2)[:3500]

    # Fixed My Mobile Render Cloud actions. These never accept shell text.
    if action.startswith("mobile_render_"):
        from pathlib import Path
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        import re

        project = (Path.home() / "my-mobile-render-cloud").resolve()
        config = project / "config" / "services.json"
        if not project.is_dir() or not config.is_file():
            raise RuntimeError("My Mobile Render Cloud project/config was not found")
        try:
            config_data = json.loads(config.read_text(encoding="utf-8"))
            configured = config_data.get("services", []) if isinstance(config_data, dict) else []
            if not isinstance(configured, list):
                raise ValueError("services must be a list")
            names = {
                item.get("name") for item in configured
                if isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", item.get("name", ""))
            }
        except (OSError, ValueError, AttributeError, TypeError) as exc:
            raise RuntimeError(f"Could not read service allowlist: {exc}") from exc

        def api(method, path):
            request = Request(
                "http://127.0.0.1:8765" + path,
                data=b"{}" if method == "POST" else None,
                headers={"Content-Type": "application/json"},
                method=method,
            )
            try:
                with urlopen(request, timeout=8) as response:
                    return json.loads(response.read(65536).decode("utf-8"))
            except HTTPError as exc:
                detail = exc.read(2000).decode("utf-8", errors="replace")
                raise RuntimeError(f"Dashboard API returned HTTP {exc.code}: {detail}") from exc

        if action == "mobile_render_health":
            return json.dumps(api("GET", "/api/health"))
        if action == "mobile_render_services":
            return json.dumps(api("GET", "/api/services"))
        if action == "mobile_render_diagnostics":
            return json.dumps({
                "health": api("GET", "/api/health"),
                "services": api("GET", "/api/services"),
            })
        prefix, separator, service_name = action.partition(":")
        if not separator or prefix not in {
            "mobile_render_start", "mobile_render_stop",
            "mobile_render_restart", "mobile_render_logs"
        }:
            raise ValueError("Unsupported My Mobile Render Cloud action")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", service_name):
            raise ValueError("Invalid configured service name")
        if service_name not in names:
            raise ValueError("Service is not present in config/services.json")
        if prefix == "mobile_render_logs":
            return json.dumps(api("GET", f"/api/services/{service_name}/logs?lines=100"))
        if prefix == "mobile_render_start":
            return json.dumps(api("POST", f"/api/services/{service_name}/start"))
        if prefix == "mobile_render_stop":
            return json.dumps(api("POST", f"/api/services/{service_name}/stop"))
        api("POST", f"/api/services/{service_name}/stop")
        return json.dumps(api("POST", f"/api/services/{service_name}/start"))

    # NotebookLM controls are routed through the on-device Accessibility companion.
    # This avoids changing Wireless debugging ports and does not use ADB.
    if action == "notebooklm_android_status":
        return json.dumps(notebooklm_companion("status"), indent=2)
    if action == "notebooklm_open":
        return json.dumps(notebooklm_companion("open"), indent=2)
    if action == "notebooklm_screen_dump":
        return json.dumps(notebooklm_companion("dump"), indent=2)[:12000]
    if action == "notebooklm_screenshot":
        import base64
        from pathlib import Path
        result = notebooklm_companion("screenshot")
        encoded = result.get("png_base64", "")
        if not encoded:
            raise RuntimeError("Companion returned no screenshot data")
        output = Path.home() / "notebooklm-video-automation" / "output"
        output.mkdir(parents=True, exist_ok=True)
        local = output / "notebooklm-screen.png"
        local.write_bytes(base64.b64decode(encoded))
        return json.dumps({"saved": str(local), "bytes": local.stat().st_size})
    if action == "notebooklm_back":
        return json.dumps(notebooklm_companion("back"))
    if action == "notebooklm_scroll":
        return json.dumps(notebooklm_companion("scroll"))
    if action.startswith("notebooklm_tap_text:"):
        import base64
        encoded = action.split(":", 1)[1]
        target = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
        if not target or len(target) > 160:
            raise ValueError("NotebookLM text selector must be 1-160 characters")
        return json.dumps(notebooklm_companion("tap_text", target=target))
    if action.startswith("notebooklm_type_text:"):
        import base64
        encoded = action.split(":", 1)[1]
        value = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
        if len(value) > 4000:
            raise ValueError("NotebookLM text input is too long")
        return json.dumps(notebooklm_companion("type_text", text=value))
    # Explicit allowlist for fixed actions.
    if action == "battery_status":
        raw = run_api(["termux-battery-status"])
        data = json.loads(raw)
        return json.dumps({
            "percentage": data.get("percentage"),
            "status": data.get("status"),
            "health": data.get("health"),
            "plugged": data.get("plugged")
        })
    if action == "git_status":
        result = subprocess.run(
            ["git", "status", "--short", "--branch"],
            cwd=os.path.expanduser("~/chatgpt-bridge"),
            capture_output=True, text=True, timeout=15
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr[:500])
        return result.stdout.strip() or "Working tree clean"


    # Isolated, non-rendering validation of FCE v5-v8. The active checkout and
    # its untracked files are never switched, reset, cleaned, or overwritten.
    if action == "fce_v5_v8_phone_validate":
        from pathlib import Path
        import sys
        root = (Path.home() / "Freefall-Cinematic-Engine-Repo").resolve()
        if not root.is_dir() or not (root / ".git").exists():
            raise RuntimeError("Fixed ~/Freefall-Cinematic-Engine-Repo Git checkout is missing.")
        remote = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=str(root),
            capture_output=True, text=True, timeout=15
        )
        if remote.returncode != 0 or remote.stdout.strip().rstrip("/") not in {
            "https://github.com/GAP2883/freefall-video-generation-with-code.git",
            "git@github.com:GAP2883/freefall-video-generation-with-code.git"
        }:
            raise RuntimeError("FCE origin does not match the expected GAP2883 repository; refusing to fetch.")
        branch = "feature/fce-v5-v8-integrated"
        worktree = (Path.home() / "Freefall-Cinematic-Engine-Repo-v5-v8-check").resolve()
        if worktree.exists():
            raise RuntimeError("Validation worktree already exists; refusing to overwrite: " + str(worktree))
        fetched = subprocess.run(
            ["git", "fetch", "--no-tags", "origin", branch], cwd=str(root),
            capture_output=True, text=True, timeout=180
        )
        if fetched.returncode != 0:
            raise RuntimeError("FCE branch fetch failed: " + (fetched.stderr or fetched.stdout)[-1200:])
        added = subprocess.run(
            ["git", "worktree", "add", "--detach", str(worktree), "FETCH_HEAD"],
            cwd=str(root), capture_output=True, text=True, timeout=90
        )
        if added.returncode != 0:
            raise RuntimeError("Could not create isolated validation worktree: " + (added.stderr or added.stdout)[-1200:])
        try:
            compiled = subprocess.run(
                [sys.executable, "-m", "compileall", "-q", "fce", "tests"],
                cwd=str(worktree), capture_output=True, text=True, timeout=120
            )
            if compiled.returncode != 0:
                raise RuntimeError("Python compile check failed: " + (compiled.stderr or compiled.stdout)[-1600:])
            tests = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(worktree), capture_output=True, text=True, timeout=360
            )
            if tests.returncode != 0:
                raise RuntimeError("FCE v5-v8 tests failed: " + (tests.stdout + "\\n" + tests.stderr)[-2200:])
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise RuntimeError("FFmpeg is not installed; source tests passed but encoder check cannot run.")
            encoder = subprocess.run(
                [ffmpeg, "-hide_banner", "-h", "encoder=qtrle"],
                capture_output=True, text=True, timeout=20
            )
            qtrle = encoder.returncode == 0 and "argb" in (encoder.stdout + encoder.stderr).lower()
            return json.dumps({
                "status": "VALIDATED_NO_RENDER",
                "branch": branch,
                "worktree": str(worktree),
                "compile_check": "passed",
                "tests": (tests.stdout.strip() or tests.stderr.strip())[-1800:],
                "ffmpeg_qtrle_encoder_available": encoder.returncode == 0,
                "argb_pixel_format_mentioned": qtrle,
                "active_checkout_modified": False,
                "render_started": False,
                "note": "The isolated worktree is retained for inspection; no dependency installation or video rendering was attempted."
            }, ensure_ascii=False, indent=2)
        except Exception:
            # Retain the isolated worktree and any test evidence for inspection.
            raise

    if action == "device_time":
        return datetime.now().astimezone().isoformat()
    if action == "storage_summary":
        total, used, free = shutil.disk_usage(os.path.expanduser("~"))
        return json.dumps({"home_total_bytes": total, "home_used_bytes": used,
                           "home_free_bytes": free})
    if action == "notify_test":
        run_api(["termux-notification", "--title", "Bridge test",
                 "--content", "Authenticated cloud bridge is connected."])
        return "Test notification sent."
    if action == "freefall_android_bootstrap":
        import freefall_android_payload
        root = os.path.realpath(os.path.expanduser("~/Freefall-Android-Work"))
        target = os.path.realpath(os.path.join(root, "android"))
        if os.path.commonpath([root, target]) != root or target == root:
            raise ValueError("Unsafe Android project path")
        os.makedirs(target, exist_ok=True)
        created, skipped = [], []
        for relative, content in freefall_android_payload.FILES.items():
            destination = os.path.realpath(os.path.join(target, relative))
            if os.path.commonpath([target, destination]) != target:
                raise ValueError("Unsafe output path")
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            if os.path.exists(destination):
                skipped.append(relative)
                continue
            with open(destination, "x", encoding="utf-8") as handle:
                handle.write(content)
            created.append(relative)
        return json.dumps({"created": created, "already_present_not_overwritten": skipped,
                           "destination": target}, indent=2)
    if action == "octop_setup":
        if shutil.which("proot-distro") is None:
            raise RuntimeError("proot-distro is not installed in Termux")
        setup_script = """set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl build-essential pkg-config libssl-dev libffi-dev libjpeg-dev zlib1g-dev libpq-dev libxml2-dev libxslt1-dev libmagic1
mkdir -p /root/Octop-Android /root/.octop
curl -LsSf https://astral.sh/uv/install.sh -o /tmp/uv-install.sh
sh /tmp/uv-install.sh
export PATH="/root/.local/bin:$PATH"
# PRoot filesystems may not support hardlinks; copy packages instead.
export UV_LINK_MODE=copy
uv python install 3.12
if [ ! -x /root/Octop-Android/.venv/bin/python ]; then
  uv venv /root/Octop-Android/.venv --python 3.12
fi
uv pip install --python /root/Octop-Android/.venv/bin/python "octop==1.0.3b12"
/root/Octop-Android/.venv/bin/octop --help
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", setup_script],
            capture_output=True, text=True, timeout=2400
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop setup failed")[-3000:])
        return "Octop v1.0.3b12 installed in Debian PRoot. Project: /root/Octop-Android; data directory: /root/.octop. CLI help:\\n" + result.stdout[-2500:]
    if action == "octop_models_list":
        # Read-only inventory of chat-eligible models; never print provider credentials.
        model_script = """python - <<'PY'
import json
from octop.cli.support.db import open_cli_services
from octop.infra.agents.providers.resolved import list_resolved_models
from octop.infra.users.preferences import get_preferred_model_from_json
with open_cli_services() as svc:
    users = svc.user_repo.list(include_disabled=False)
    admins = [u for u in users if str(u.role).lower() == "admin"]
    target = admins[0] if len(admins) == 1 else (users[0] if len(users) == 1 else None)
    if target is None:
        print(json.dumps({"error": "Could not safely identify one Octop account. Multiple enabled users/admins found."}))
        raise SystemExit(0)
    models = list_resolved_models(svc.provider_repo.list_all())
    rows = [{"ref": f"{m['provider_name']}/{m['model']}", "name": m.get("name") or m["model"],
             "provider": m["provider_display_name"], "kind": m["provider_kind"]}
            for m in models]
    print(json.dumps({"username": target.username,
        "preferred_model": get_preferred_model_from_json(target.preferences_json),
        "models": rows}, ensure_ascii=False))
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", model_script],
            capture_output=True, text=True, timeout=45
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop model listing failed")[-1500:])
        return result.stdout[-3500:] or "(model list returned no output)"
    if action.startswith("octop_model_set:"):
        model_ref = action.split(":", 1)[1].strip()
        if len(model_ref) > 240 or model_ref.count("/") != 1 or any(c.isspace() for c in model_ref):
            raise ValueError("Model reference must be provider/model")
        model_script = """import json, os
from octop.cli.support.db import open_cli_services
from octop.infra.agents.providers.resolved import list_resolved_models
from octop.infra.users.preferences import merge_model_preferences_json, get_preferred_model_from_json
ref = os.environ["MODEL_REF"]
with open_cli_services() as svc:
    users = svc.user_repo.list(include_disabled=False)
    admins = [u for u in users if str(u.role).lower() == "admin"]
    target = admins[0] if len(admins) == 1 else (users[0] if len(users) == 1 else None)
    if target is None:
        raise RuntimeError("Could not safely identify one Octop account; no settings were changed.")
    models = list_resolved_models(svc.provider_repo.list_all())
    allowed = {f"{m['provider_name']}/{m['model']}" for m in models}
    if ref not in allowed:
        raise ValueError("That model is not currently available from an enabled provider with credentials.")
    previous = get_preferred_model_from_json(target.preferences_json)
    merged = merge_model_preferences_json(target.preferences_json, preferred_model=ref)
    svc.user_repo.set_preferences_json(target.id, merged)
    check = svc.user_repo.get(target.id)
    selected = get_preferred_model_from_json(check.preferences_json if check else None)
    if selected != ref:
        raise RuntimeError("Model preference verification failed.")
    print(json.dumps({"status":"updated","username":target.username,
                      "previous_model":previous,"preferred_model":selected}))
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "env", "MODEL_REF=" + model_ref, "python", "-"],
            input=model_script, capture_output=True, text=True, timeout=45
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop model update failed")[-1500:])
        return result.stdout[-1800:] or "(model update returned no output)"
    if action == "octop_provider_diagnostic":
        diagnostic_script = """set +e
cd /root/Octop-Android
/root/Octop-Android/.venv/bin/python - <<'PY'
import asyncio, json
from octop.cli.support.db import open_cli_services, resolve_cli_locale
from octop.infra.agents.providers.probe import probe_provider_row
with open_cli_services() as svc:
    row = svc.provider_repo.get(1)
    if row is None:
        print("Provider 1 not found")
    else:
        print("Provider:", row.name, "| kind:", row.kind, "| base URL:", row.base_url)
        print("Model IDs:", [m.get("id") for m in row.get_models() if isinstance(m, dict)])
        result = asyncio.run(probe_provider_row(row, model_id="gemini-3-flash-preview", locale=resolve_cli_locale()))
        print("Probe result:", json.dumps(result, ensure_ascii=False))
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", diagnostic_script],
            capture_output=True, text=True, timeout=90
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop probe diagnostic failed")[-2000:])
        return result.stdout[:3700] or "(probe returned no output)"
    if action == "octop_init_help":
        init_script = """export PATH="/root/.local/bin:$PATH"
cd /root/Octop-Android
/root/Octop-Android/.venv/bin/octop init --help
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", init_script],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop init help failed")[-2500:])
        return result.stdout[-2500:]
    if action == "octop_http_probe":
        # Lightweight bridge-to-Octop check; avoids importing or scanning Octop packages.
        probe_script = """python - <<'PY'
import json
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
for path in ("/health", "/"):
    url = "http://127.0.0.1:8088" + path
    try:
        with urlopen(url, timeout=6) as response:
            print(json.dumps({"path": path, "status": response.status,
                              "content_type": response.headers.get("Content-Type", "")}))
    except HTTPError as exc:
        print(json.dumps({"path": path, "status": exc.code,
                          "content_type": exc.headers.get("Content-Type", "")}))
    except Exception as exc:
        print(json.dumps({"path": path, "error": str(exc)[:240]}))
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", probe_script],
            capture_output=True, text=True, timeout=25
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop HTTP probe failed")[-1200:])
        return result.stdout[:1800] or "(probe returned no output)"
    if action == "octop_chat_test":
        # Read only known Octop source files without importing the Octop package.
        # This avoids slow package initialization and broad recursive scans in PRoot.
        inspect_script = """python - <<'PY'
from pathlib import Path
import re
venv_lib = Path("/root/Octop-Android/.venv/lib")
candidates = list(venv_lib.glob("python*/site-packages/octop"))
root = next((p for p in candidates if p.is_dir()), None)
if root is None:
    print("Octop package directory not found in the expected virtualenv site-packages.")
    raise SystemExit(2)
print("package_root:", root)
targets = {
    "api/routers/chat/ws.py": [(1, 110), (270, 325)],
    "api/routers/chat/models.py": [(85, 145)],
    "api/routers/chat/__init__.py": [(1, 100)],
    "api/app.py": [(1, 100)],
}
for rel, ranges in targets.items():
    path = root / rel
    print("\\n###", rel, "exists:", path.is_file())
    if not path.is_file():
        continue
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for first, last in ranges:
        if first > len(lines):
            continue
        print(f"--- lines {first}-{min(last, len(lines))} ---")
        for i in range(first - 1, min(last, len(lines))):
            line = lines[i]
            if len(line) > 220:
                line = line[:220] + "..."
            print(f"{i+1}: {line}")
    for n, line in enumerate(lines, 1):
        if re.search(r"@\\w+\\.(?:websocket|get|post)\\(", line):
            print(f"ROUTE {rel}:{n}: {line.strip()[:200]}")
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", inspect_script],
            capture_output=True, text=True, timeout=40
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop chat inspection failed")[-1800:])
        return result.stdout[:6500] or "(diagnostic returned no output)"
    if action == "fce_production_preview":
        from pathlib import Path
        import sys
        import json as _json

        root = (Path.home() / "Freefall-Cinematic-Engine-Repo").resolve()
        if not root.is_dir() or not (root / ".git").is_dir():
            raise RuntimeError("The fixed ~/Freefall-Cinematic-Engine-Repo clone is missing.")
        branch = "feature/cinematic-scene-production-v1"
        status = subprocess.run(["git", "status", "--porcelain"], cwd=str(root),
                                capture_output=True, text=True, timeout=20)
        if status.returncode != 0:
            raise RuntimeError("Could not inspect the FCE repository working tree.")
        if status.stdout.strip():
            raise RuntimeError("FCE repository has local changes; refusing to overwrite or switch branches.")
        fetched = subprocess.run(["git", "fetch", "origin", branch], cwd=str(root),
                                 capture_output=True, text=True, timeout=180)
        if fetched.returncode != 0:
            raise RuntimeError((fetched.stderr or fetched.stdout or "FCE feature fetch failed")[-1000:])
        exists = subprocess.run(["git", "rev-parse", "--verify", "refs/heads/" + branch],
                                cwd=str(root), capture_output=True, text=True, timeout=15)
        if exists.returncode == 0:
            checked_out = subprocess.run(["git", "checkout", branch], cwd=str(root), capture_output=True, text=True, timeout=30)
            if checked_out.returncode != 0:
                raise RuntimeError((checked_out.stderr or checked_out.stdout or "Could not select FCE production branch")[-700:])
            merged = subprocess.run(["git", "merge", "--ff-only", "FETCH_HEAD"], cwd=str(root),
                                    capture_output=True, text=True, timeout=60)
            if merged.returncode != 0:
                raise RuntimeError("FCE feature branch cannot fast-forward safely: " + (merged.stderr or merged.stdout)[-700:])
        else:
            created = subprocess.run(["git", "checkout", "-b", branch, "FETCH_HEAD"], cwd=str(root),
                                     capture_output=True, text=True, timeout=30)
            if created.returncode != 0:
                raise RuntimeError((created.stderr or created.stdout or "Could not select FCE production branch")[-700:])
        python = root / ".venv" / "bin" / "python"
        if not python.is_file():
            raise RuntimeError("FCE repository virtual environment is missing; no environment was created automatically.")
        if shutil.which("espeak-ng") is None:
            pkg = shutil.which("pkg")
            if not pkg:
                raise RuntimeError("eSpeak NG is required but the Termux pkg manager is unavailable.")
            install = subprocess.run([pkg, "install", "-y", "espeak-ng"], capture_output=True,
                                     text=True, timeout=900)
            if install.returncode != 0 or shutil.which("espeak-ng") is None:
                raise RuntimeError("Could not install eSpeak NG: " + (install.stderr or install.stdout)[-900:])
        tests = subprocess.run([str(python), "-m", "pytest", "-q"], cwd=str(root), capture_output=True, text=True, timeout=300)
        if tests.returncode != 0:
            raise RuntimeError("FCE test suite failed; render was not started: " + (tests.stderr or tests.stdout)[-1800:])
        storyboard = root / "phone-projects" / "devotional-test" / "storyboard-director.json"
        if not storyboard.is_file():
            raise RuntimeError("The fixed devotional director storyboard is missing from the FCE repository.")
        exports = root / "exports"
        exports.mkdir(parents=True, exist_ok=True)
        doctor = subprocess.run([str(python), "-m", "fce", "doctor", "--path", str(exports)],
                                cwd=str(root), capture_output=True, text=True, timeout=45)
        if doctor.returncode != 0:
            raise RuntimeError("FCE safety preflight blocked production: " + (doctor.stderr or doctor.stdout)[-1800:])
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output = exports / ("devotional-voiced-preview-" + stamp + ".mp4")
        result = subprocess.run(
            [str(python), "-m", "fce", "render-production",
             "--storyboard", str(storyboard), "--output", str(output)],
            cwd=str(root), capture_output=True, text=True, timeout=1800
        )
        if result.returncode != 0:
            raise RuntimeError("FCE production stopped safely: " + (result.stderr or result.stdout or "no report")[-2500:])
        return result.stdout[-3500:] or "FCE voiced production preview completed."

    if action == "fce_video_inspect":
        from fce_video_inspect import inspect_video
        return inspect_video()

    if action == "fce_media_review":
        from fce_media_review import review_video
        return review_video()

    if action == "fce_repo_render_preview":
        from fce_repo_render import render_preview
        return render_preview()

    if action == "fce_repo_render_cinematic_preview":
        from fce_repo_render import render_cinematic_preview
        return render_cinematic_preview()

    if action == "fce_repo_render_cinematic_preview_v3":
        from fce_repo_render import render_cinematic_preview_v3
        return render_cinematic_preview_v3()

    if action == "fce_sample_video":
        from pathlib import Path
        root = (Path.home() / "Freefall-Cinematic-Engine").resolve()
        if not root.is_dir() or not (root / "fce").is_dir():
            raise RuntimeError("Fixed ~/Freefall-Cinematic-Engine project is missing.")
        python = root / ".venv" / "bin" / "python"
        if not python.is_file():
            raise RuntimeError("FCE virtualenv Python is missing; run the FCE setup first.")
        renderer = Path(__file__).resolve().with_name("fce_sample_video.py")
        if not renderer.is_file():
            raise RuntimeError("Bundled procedural sample renderer is missing; update the Bridge repository.")
        result = subprocess.run(
            [str(python), str(renderer)],
            cwd=str(root), capture_output=True, text=True, timeout=900
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "FCE sample render failed")[-2500:])
        return result.stdout[-3500:] or "FCE sample renderer completed without a report."

    if action == "fce_doctor":
        from pathlib import Path
        import sys
        root = (Path.home() / "Freefall-Cinematic-Engine").resolve()
        if not root.is_dir() or not (root / "fce").is_dir():
            raise RuntimeError("The fixed ~/Freefall-Cinematic-Engine project was not found.")
        result = subprocess.run(
            [sys.executable, "-m", "fce", "doctor", "--path", str(root)],
            cwd=str(root), capture_output=True, text=True, timeout=35
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "FCE doctor failed")[-1200:])
        return result.stdout[-3000:] or "FCE doctor completed with no report."

    if action.startswith("fce_storyboard_import:"):
        import re
        import sys
        from pathlib import Path
        payload_id = action.split(":", 1)[1]
        if not re.fullmatch(r"[0-9a-f]{32}", payload_id):
            raise ValueError("Invalid FCE storyboard transfer id.")
        response = SESSION.get(
            BASE + "/device/fce/storyboards/" + payload_id,
            headers=HEADERS, timeout=30
        )
        response.raise_for_status()
        payload = response.json()
        slug = payload.get("project_slug", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", slug):
            raise ValueError("Server returned an unsafe FCE project slug.")
        root = (Path.home() / "Freefall-Cinematic-Engine").resolve()
        if not root.is_dir() or not (root / "fce").is_dir():
            raise RuntimeError("The fixed ~/Freefall-Cinematic-Engine project was not found.")
        project = (root / "projects" / slug).resolve()
        if not project.is_relative_to(root / "projects") or not project.is_dir():
            raise RuntimeError("The requested existing FCE project folder was not found or resolved outside projects/.")
        encoded_plan = payload.get("storyboard_json")
        if not isinstance(encoded_plan, str) or len(encoded_plan.encode("utf-8")) > 512000:
            raise ValueError("Storyboard payload is missing or exceeds 512 KB.")
        plan = json.loads(encoded_plan)
        if not isinstance(plan, dict) or plan.get("schema_version") != "fce.storyboard.v1":
            raise ValueError("Unsupported FCE storyboard schema.")
        destination = project / ("storyboard-bridge-" + payload_id[:8] + ".json")
        if destination.exists():
            raise FileExistsError("Refusing to overwrite existing storyboard: " + destination.name)
        with destination.open("x", encoding="utf-8") as handle:
            json.dump(plan, handle, ensure_ascii=False, indent=2)
            handle.write("\\n")
        try:
            check = subprocess.run(
                [sys.executable, "-m", "fce_storyboard", "validate", str(destination)],
                cwd=str(root), capture_output=True, text=True, timeout=45
            )
            if check.returncode != 0:
                destination.unlink(missing_ok=True)
                raise RuntimeError("FCE storyboard validation failed: " + (check.stderr or check.stdout)[-1200:])
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return json.dumps({
            "status": "IMPORTED_AND_VALIDATED",
            "project": str(project),
            "storyboard": str(destination),
            "validation": check.stdout.strip(),
            "original_files_overwritten": False
        }, ensure_ascii=False, indent=2)



    # Read-only, bounded source inventory for the fixed FCE project.
    if action == "fce_source_list":
        from pathlib import Path
        root = (Path.home() / "Freefall-Cinematic-Engine").resolve()
        if not root.is_dir() or not (root / "fce").is_dir():
            raise RuntimeError("The fixed ~/Freefall-Cinematic-Engine project was not found.")
        allowed = {".py", ".toml", ".md", ".json", ".txt", ".yml", ".yaml", ".ini", ".cfg"}
        excluded = {".git", ".venv", "__pycache__", "exports", "output", "outputs", "logs", "cache", ".pytest_cache", "node_modules"}
        rows = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(root)
            if any(part in excluded or part.startswith(".") and part not in {".github"} for part in rel.parts):
                continue
            if path.suffix.lower() not in allowed:
                continue
            if any(token in path.name.lower() for token in ("secret", "token", "credential", "password", ".env")):
                continue
            size = path.stat().st_size
            if size > 512000:
                continue
            rows.append({"path": rel.as_posix(), "bytes": size})
            if len(rows) >= 160:
                break
        return json.dumps({"root": "~/Freefall-Cinematic-Engine", "files": rows,
                           "count": len(rows), "read_only": True}, ensure_ascii=False)

    if action.startswith("fce_source_read:"):
        import base64
        import re
        from pathlib import Path
        encoded, separator, offset_text = action[len("fce_source_read:"):].partition(":")
        if not separator or not re.fullmatch(r"[A-Za-z0-9_-]{1,500}", encoded):
            raise ValueError("Invalid FCE source path token.")
        if not re.fullmatch(r"0|[1-9][0-9]{0,7}", offset_text):
            raise ValueError("Invalid source character offset.")
        relative = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
        rel = Path(relative)
        if rel.is_absolute() or not rel.parts or any(part in ("", ".", "..") for part in rel.parts):
            raise ValueError("Unsafe relative source path.")
        allowed = {".py", ".toml", ".md", ".json", ".txt", ".yml", ".yaml", ".ini", ".cfg"}
        excluded = {".git", ".venv", "__pycache__", "exports", "output", "outputs", "logs", "cache", ".pytest_cache", "node_modules"}
        if rel.suffix.lower() not in allowed or any(part in excluded or part.startswith(".") and part != ".github" for part in rel.parts):
            raise ValueError("This path is outside the FCE source allowlist.")
        if any(token in rel.name.lower() for token in ("secret", "token", "credential", "password", ".env")):
            raise ValueError("Sensitive-looking filenames cannot be exported.")
        root = (Path.home() / "Freefall-Cinematic-Engine").resolve()
        candidate = root / rel
        if candidate.is_symlink():
            raise ValueError("Symbolic links cannot be exported.")
        target = candidate.resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise RuntimeError("FCE source file not found or resolved outside the project.")
        if target.stat().st_size > 512000:
            raise ValueError("Source file exceeds the 512 KB per-file limit.")
        text = target.read_text(encoding="utf-8")
        offset = int(offset_text)
        chunk = text[offset:offset + 2600]
        next_offset = offset + len(chunk)
        return json.dumps({"path": rel.as_posix(), "offset": offset,
                           "next_offset": next_offset if next_offset < len(text) else None,
                           "total_chars": len(text), "content": chunk}, ensure_ascii=False)

    raise ValueError("Action is not allowlisted")

def main():
    print("ChatGPT Termux Bridge agent started. Ctrl+C to stop.")
    while True:
        try:
            r = SESSION.get(BASE + "/device/next", headers=HEADERS, timeout=60)
            r.raise_for_status()
            job = r.json().get("job")
            if job:
                job_id, action = job["id"], job["action"]
                try:
                    result = execute(action)
                    payload = {"status": "completed", "result": result}
                except Exception as e:
                    payload = {"status": "failed", "result": str(e)[:1000]}
                rr = SESSION.post(BASE + f"/device/jobs/{job_id}/result",
                                  headers=HEADERS, json=payload, timeout=60)
                rr.raise_for_status()
                print(f"{action}: {payload['status']} — {payload['result']}")
        except KeyboardInterrupt:
            print("\nAgent stopped.")
            break
        except Exception as e:
            print("Connection/agent error:", str(e)[:300])
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()
