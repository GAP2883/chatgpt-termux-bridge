import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

HOME = Path.home()
ROOT = HOME / "chatgpt-bridge"
AGENT = ROOT / "agent.py"
PID_FILE = ROOT / ".bridge-agent.pid"
LOG_FILE = ROOT / "bridge-agent.log"
LOCK_FILE = ROOT / ".bridge-supervisor.lock"
BASE = os.environ.get("BRIDGE_URL", "").rstrip("/")
TOKEN = os.environ.get("DEVICE_TOKEN", "")
HEADERS = {"X-Device-Token": TOKEN}
SESSION = requests.Session()
child = None


def start_agent():
    global child
    if child is not None and child.poll() is None:
        return "already running"
    if not AGENT.is_file():
        raise RuntimeError(f"Agent file not found: {AGENT}")
    log = open(LOG_FILE, "a", encoding="utf-8")
    child = subprocess.Popen(
        [sys.executable, str(AGENT)],
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=os.environ.copy(),
    )
    log.close()
    PID_FILE.write_text(str(child.pid), encoding="ascii")
    time.sleep(1)
    if child.poll() is not None:
        raise RuntimeError(f"Agent exited during startup; inspect {LOG_FILE}")
    return f"started (pid {child.pid})"


def stop_agent():
    global child
    if child is None or child.poll() is not None:
        child = None
        PID_FILE.unlink(missing_ok=True)
        return "already stopped"
    pid = child.pid
    child.terminate()
    try:
        child.wait(timeout=8)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=3)
    child = None
    PID_FILE.unlink(missing_ok=True)
    return f"stopped (pid {pid})"


def agent_status():
    if child is not None and child.poll() is None:
        return f"running (pid {child.pid})"
    return "stopped"


def handle(action):
    if action == "status":
        return agent_status()
    if action == "start":
        return start_agent()
    if action == "stop":
        return stop_agent()
    if action == "restart":
        stop_agent()
        return start_agent()
    raise ValueError("Unsupported supervisor action")


def report(job_id, status, result):
    response = SESSION.post(
        f"{BASE}/supervisor/jobs/{job_id}/result",
        headers=HEADERS,
        json={"status": status, "result": str(result)[:3500]},
        timeout=30,
    )
    response.raise_for_status()


def main():
    global child
    if not BASE.startswith("https://") or len(TOKEN) < 32:
        raise SystemExit("BRIDGE_URL and DEVICE_TOKEN must be configured in the Termux environment")
    ROOT.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["termux-wake-lock"], check=False, timeout=8,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    with open(LOCK_FILE, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Bridge supervisor is already running")
        print("Termux Bridge supervisor started.", flush=True)
        start_agent()
        while True:
            try:
                response = SESSION.get(f"{BASE}/supervisor/next", headers=HEADERS, timeout=45)
                response.raise_for_status()
                job = response.json().get("job")
                if job:
                    try:
                        result = handle(job["action"])
                        report(job["id"], "completed", result)
                        print(f'{job["action"]}: {result}', flush=True)
                    except Exception as exc:
                        report(job["id"], "failed", str(exc))
                        print(f'{job["action"]}: failed: {exc}', flush=True)
            except KeyboardInterrupt:
                stop_agent()
                try:
                    subprocess.run(["termux-wake-unlock"], check=False, timeout=8,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass
                print("Supervisor stopped.", flush=True)
                return
            except Exception as exc:
                print(f"Supervisor connection error: {str(exc)[:250]}", flush=True)
            time.sleep(4)


if __name__ == "__main__":
    main()
