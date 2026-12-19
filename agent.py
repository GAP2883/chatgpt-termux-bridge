import os, time, subprocess, requests, json, shutil, shlex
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

def execute(action):
    # Explicit allowlist. Shell commands are tokenized and run without a shell.
    if action.startswith("run_shell_command:"):
        command = action.split(":", 1)[1]
        if not command or len(command) > 500:
            raise ValueError("Command must contain 1–500 characters")
        try:
            parts = shlex.split(command)
        except ValueError as exc:
            raise ValueError(f"Invalid command syntax: {exc}")
        freefall_commands = (
            ["sed", "-n", "75,125p", "clients/protocol/src/lib.rs"],
            ["grep", "-R", "-n", "CAPABILITIES", "clients"],
            ["grep", "-R", "-n", "-E", "const CAPABILITIES|CAPABILITIES *=", "clients"],
        )
        git_commands = (
            ["git", "diff", "--", "agent.py"],
            ["git", "stash", "show", "-p", "stash@{0}"],
            ["git", "pull", "origin", "master"],
        )
        if not parts or (parts[0] not in {"pwd", "ls", "date", "uname", "whoami", "df", "du"} and parts not in git_commands and parts not in freefall_commands):
            raise ValueError("Command not allowed. Only basic read-only commands, approved Git commands, and three exact read-only Freefall inspection commands are supported")
        if any(token in {";", "&&", "||", "|", ">", ">>", "<", "$(", "`"} or token.startswith("/") or ".." in token.split("/") for token in parts[1:]):
            raise ValueError("Shell operators and absolute or parent-directory paths are not allowed")
        if parts in git_commands:
            command_cwd = os.path.expanduser("~/chatgpt-bridge")
        elif parts in freefall_commands:
            command_cwd = os.path.expanduser("~/Freefall-Android-Work")
        else:
            command_cwd = os.path.expanduser("~")
        result = subprocess.run(parts, cwd=command_cwd, capture_output=True,
                                text=True, timeout=15, shell=False)
        output = result.stdout.strip()
        if result.returncode != 0:
            raise RuntimeError((result.stderr or output or "Command failed")[:1000])
        return output[:3500] or "(command completed with no output)"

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
    if action == "octop_chat_test":
        # Read-only Octop server diagnosis. Reports process state, service status,
        # config flag (never secrets), and HTTP status/headers for local endpoints.
        inspect_script = """/root/Octop-Android/.venv/bin/python - <<'PY'
import json, urllib.request, urllib.error, subprocess, os
from pathlib import Path
home = Path("/root/.octop")
cfg_path = home / "config.json"
try:
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    print("config_exists:", cfg_path.exists())
    print("enable_api_docs:", cfg.get("enable_api_docs", "(unset/default)"))
    print("configured_port:", cfg.get("port", 8088))
except Exception as exc:
    print("config_read_error:", type(exc).__name__)
try:
    p = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True, timeout=5)
    lines = [x.strip() for x in p.stdout.splitlines() if "/.venv/bin/octop run" in x.lower() or "uvicorn" in x.lower()]
    print("server_processes:", [x[:220] for x in lines[:5]] or "none")
except Exception as exc:
    print("process_check_error:", type(exc).__name__)
try:
    p = subprocess.run(["/root/Octop-Android/.venv/bin/octop", "service", "status"],
                       capture_output=True, text=True, timeout=15)
    print("service_status_exit:", p.returncode)
    print("service_status:", (p.stdout + p.stderr).strip()[:1200] or "(no output)")
except Exception as exc:
    print("service_status_error:", type(exc).__name__, str(exc)[:200])
# Discover actual FastAPI route declarations from the installed Octop package.
try:
    import re, octop
    package_root = Path(octop.__file__).resolve().parent
    for relpath, ranges in {
        "api/routers/chat/ws.py": [(213, 255)],
        "api/routers/chat/models.py": [(1, 120)],
        "api/routers/chat/routes.py": [(210, 305)],
        "api/app.py": [(180, 235)]
    }.items():
        target = package_root / relpath
        if target.exists():
            lines = target.read_text(encoding="utf-8").splitlines()
            for first, last in ranges:
                print("SOURCE", relpath, first, last)
                for idx in range(first - 1, min(last, len(lines))):
                    print(f"{idx+1}: {lines[idx][:150]}")
    route_hits = []
    scan_root = package_root / "api"
    for source in scan_root.rglob("*.py"):
        rel = str(source.relative_to(package_root)).lower()
        if source.name != "app.py" and not any(word in rel for word in ("chat", "message", "conversation", "thread", "turn", "run")):
            continue
        try:
            source_lines = source.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for number, line in enumerate(source_lines, 1):
            if ("RouterSpec(" in line or "include_router(" in line or
                re.search(r"@\\w+\\.(?:get|post|put|patch|delete)\\(", line)):
                route_hits.append(f"{rel}:{number}: {line.strip()[:220]}")
    print("chat_route_declarations:", route_hits[:55] or "none found")
    print("octop_package:", str(package_root))
except Exception as exc:
    print("route_scan_error:", type(exc).__name__, str(exc)[:180])
for path in ("/health", "/", "/openapi.json", "/api/openapi.json", "/api/docs"):
    try:
        req = urllib.request.Request("http://127.0.0.1:8088" + path)
        with urllib.request.urlopen(req, timeout=4) as r:
            body = r.read(300)
            print("http", path, "status", r.status, "type", r.headers.get("Content-Type"),
                  "length", r.headers.get("Content-Length"), "sample", repr(body[:120]))
    except urllib.error.HTTPError as exc:
        body = exc.read(300)
        print("http", path, "status", exc.code, "type", exc.headers.get("Content-Type"),
              "length", exc.headers.get("Content-Length"), "sample", repr(body[:120]))
    except Exception as exc:
        print("http", path, "error", type(exc).__name__, str(exc)[:180])
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", inspect_script],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop server diagnostic failed")[-1800:])
        return result.stdout[:3500] or "(diagnostic returned no output)"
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
