import os, time, subprocess, requests, json, shutil, re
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

def adb_device_serial():
    """Return the single online ADB device, auto-discovering this phone's changing
    Wireless debugging port through mDNS when no device is currently connected."""
    def online_devices():
        output = run_api(["adb", "devices", "-l"], timeout=12)
        found = []
        for line in output.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[1] == "device":
                found.append(fields[0])
        return output, found

    output, found = online_devices()
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        raise RuntimeError("Multiple ADB devices are connected; disconnect extras so the intended phone is unambiguous.")

    interfaces = subprocess.run(
        ["ip", "-o", "-4", "addr", "show"],
        capture_output=True, text=True, timeout=8
    )
    local_ips = {
        match.group(1) for match in re.finditer(r"\\binet\\s+(\\d+\\.\\d+\\.\\d+\\.\\d+)", interfaces.stdout)
        if not match.group(1).startswith("127.")
    }
    if not local_ips:
        route = subprocess.run(
            ["ip", "route", "get", "1.1.1.1"],
            capture_output=True, text=True, timeout=8
        )
        match = re.search(r"\\bsrc\\s+(\\d+\\.\\d+\\.\\d+\\.\\d+)", route.stdout)
        if match:
            local_ips.add(match.group(1))
    if not local_ips:
        raise RuntimeError("No online ADB device and could not determine this phone's local IP. Enable Wireless debugging and reconnect.")

    mdns = subprocess.run(
        ["adb", "mdns", "services"],
        capture_output=True, text=True, timeout=12
    )
    if mdns.returncode != 0:
        detail = (mdns.stderr or mdns.stdout or "mDNS discovery unavailable").strip()
        raise RuntimeError("No online ADB device; mDNS discovery failed: " + detail[:400])

    endpoints = set()
    for line in mdns.stdout.splitlines():
        if "_adb-tls-connect._tcp" not in line:
            continue
        endpoint = re.search(r"(\d+\.\d+\.\d+\.\d+):(\d+)", line)
        if endpoint and endpoint.group(1) in local_ips:
            endpoints.add(endpoint.group(0))
    if len(endpoints) != 1:
        raise RuntimeError(
            "No online ADB device. Could not uniquely discover this phone's Wireless debugging port via mDNS. "
            "Open Developer options > Wireless debugging and reconnect; current ADB list: " + output[:500]
        )

    endpoint = next(iter(endpoints))
    connect = subprocess.run(
        ["adb", "connect", endpoint],
        capture_output=True, text=True, timeout=12
    )
    output, found = online_devices()
    if endpoint in found:
        return endpoint
    detail = (connect.stdout or connect.stderr or output).strip()
    raise RuntimeError("Automatic ADB reconnect to " + endpoint + " did not produce an online device: " + detail[:500])


def adb_run(serial, args, timeout=15):
    return run_api(["adb", "-s", serial, *args], timeout=timeout)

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

    # Fixed NotebookLM Android controls. Device serial is discovered dynamically;
    # Wireless debugging port changes are handled through local mDNS discovery.
    if action == "notebooklm_android_status":
        serial = adb_device_serial()
        devices = run_api(["adb", "devices", "-l"], timeout=12)
        model = adb_run(serial, ["shell", "getprop", "ro.product.model"], timeout=12)
        android = adb_run(serial, ["shell", "getprop", "ro.build.version.release"], timeout=12)
        packages = adb_run(serial, ["shell", "pm", "list", "packages"], timeout=20)
        package = "com.google.android.apps.labs.language.tailwind"
        installed = any(line.strip() == "package:" + package for line in packages.splitlines())
        return json.dumps({"device_serial": serial, "devices": devices, "model": model, "android": android,
                           "notebooklm_package": package, "notebooklm_installed": installed}, indent=2)
    if action == "notebooklm_open":
        serial = adb_device_serial()
        package = "com.google.android.apps.labs.language.tailwind"
        packages = adb_run(serial, ["shell", "pm", "list", "packages", package], timeout=15)
        if "package:" + package not in packages:
            raise RuntimeError("NotebookLM Android package was not found. No app was launched.")
        adb_run(serial, ["shell", "monkey", "-p", package, "1"], timeout=15)
        return "NotebookLM launch requested on " + serial
    if action == "notebooklm_screen_dump":
        serial = adb_device_serial()
        result = subprocess.run(["adb", "-s", serial, "shell", "uiautomator", "dump", "/sdcard/notebooklm-window.xml"],
                                capture_output=True, text=True, timeout=25)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "UIAutomator dump failed")[:800])
        xml = adb_run(serial, ["shell", "cat", "/sdcard/notebooklm-window.xml"], timeout=12)
        return xml[:3500]
    if action == "notebooklm_screenshot":
        from pathlib import Path
        serial = adb_device_serial()
        output = Path.home() / "notebooklm-video-automation" / "output"
        output.mkdir(parents=True, exist_ok=True)
        remote = "/sdcard/notebooklm-screen.png"
        adb_run(serial, ["shell", "screencap", "-p", remote], timeout=20)
        local = output / "notebooklm-screen.png"
        adb_run(serial, ["pull", remote, str(local)], timeout=30)
        return json.dumps({"device_serial": serial, "saved": str(local), "bytes": local.stat().st_size})
    if action == "notebooklm_back":
        serial = adb_device_serial()
        adb_run(serial, ["shell", "input", "keyevent", "4"], timeout=12)
        return "Android Back key sent to " + serial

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
