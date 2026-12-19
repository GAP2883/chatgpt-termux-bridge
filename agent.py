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
        diagnostic_script = """python - <<'PY'
import os
root = "/root/Octop-Android/.venv/lib/python3.12/site-packages/octop"
candidates = []
for current, dirs, files in os.walk(root):
    dirs[:] = [d for d in dirs if d not in {"__pycache__", "tests", "migrations"}]
    for name in files:
        if name.endswith(".py"):
            path = os.path.join(current, name)
            rel = os.path.relpath(path, root)
            low = rel.lower()
            if any(x in low for x in ("provider", "model", "llm", "completion", "chat", "cli")):
                candidates.append(path)
print("=== Relevant source files ===")
for path in sorted(candidates)[:45]:
    print(os.path.relpath(path, root))
print("=== Matching implementation lines ===")
terms = ("AsyncOpenAI", "OpenAI(", "chat.completions", "completions.create", "base_url", "def test", "provider test", "api_key")
shown = 0
for path in sorted(candidates):
    try:
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if any(t in line for t in terms):
                    print(f"{os.path.relpath(path, root)}:{n}:{line.rstrip()}")
                    shown += 1
                    if shown >= 65:
                        raise SystemExit
    except (OSError, UnicodeError):
        pass
PY
"""
        result = subprocess.run(
            ["proot-distro", "login", "debian", "--", "bash", "-lc", diagnostic_script],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Octop provider diagnostic failed")[-2000:])
        return result.stdout[:3700] or "(no matching provider implementation lines found)"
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
