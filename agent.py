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
    # Share one fixed V4 PNG through the authenticated bridge; no arbitrary paths.
    if action == "fce_share_v4_image":
        from pathlib import Path
        import uuid
        image_path = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports" / "environment-vrindavan-v4-test.png").resolve()
        expected_root = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports").resolve()
        if image_path.parent != expected_root or not image_path.is_file():
            raise RuntimeError("Expected V4 image was not found at ~/Freefall-Cinematic-Engine-Repo/exports/environment-vrindavan-v4-test.png")
        if image_path.stat().st_size > 8 * 1024 * 1024:
            raise RuntimeError("V4 image exceeds the 8 MB sharing limit")
        with image_path.open("rb") as handle:
            signature = handle.read(8)
        if signature != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("The fixed V4 image is not a valid PNG")
        media_id = uuid.uuid4().hex
        with image_path.open("rb") as handle:
            response = SESSION.put(BASE + "/device/media/" + media_id, headers={**HEADERS, "Content-Type":"image/png"}, data=handle, timeout=90)
        response.raise_for_status()
        result = response.json()
        return json.dumps({"status":"uploaded","image_url":BASE + result["url"],"bytes":result["bytes"],"expires_in_hours":24},ensure_ascii=False)


    # Share one fixed V5 hybrid PNG through the authenticated bridge; no arbitrary paths.
    if action == "fce_share_v5_image":
        from pathlib import Path
        import uuid
        image_path = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports" / "environment-vrindavan-v5-hybrid.png").resolve()
        expected_root = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports").resolve()
        if image_path.parent != expected_root or not image_path.is_file():
            raise RuntimeError("Expected V5 image was not found at ~/Freefall-Cinematic-Engine-Repo/exports/environment-vrindavan-v5-hybrid.png")
        size = image_path.stat().st_size
        if size <= 0 or size > 8 * 1024 * 1024:
            raise RuntimeError("V5 image is empty or exceeds the 8 MB sharing limit")
        with image_path.open("rb") as handle:
            signature = handle.read(8)
        if signature != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("The fixed V5 image is not a valid PNG")
        media_id = uuid.uuid4().hex
        with image_path.open("rb") as handle:
            response = SESSION.put(BASE + "/device/media/" + media_id, headers={**HEADERS, "Content-Type":"image/png"}, data=handle, timeout=90)
        response.raise_for_status()
        result = response.json()
        return json.dumps({"status":"uploaded","image_url":BASE + result["url"],"bytes":result["bytes"],"expires_in_hours":24},ensure_ascii=False)


    # Share one fixed V6 photograph-first PNG through the authenticated bridge; no arbitrary paths.
    if action == "fce_share_v6_image":
        from pathlib import Path
        import uuid
        image_path = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports" / "environment-vrindavan-v6-1920x1080.png").resolve()
        expected_root = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports").resolve()
        if image_path.parent != expected_root or not image_path.is_file():
            raise RuntimeError("Expected V6 image was not found at ~/Freefall-Cinematic-Engine-Repo/exports/environment-vrindavan-v6-1920x1080.png")
        size = image_path.stat().st_size
        if size <= 0 or size > 8 * 1024 * 1024:
            raise RuntimeError("V6 image is empty or exceeds the 8 MB sharing limit")
        with image_path.open("rb") as handle:
            signature = handle.read(8)
        if signature != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("The fixed V6 image is not a valid PNG")
        media_id = uuid.uuid4().hex
        with image_path.open("rb") as handle:
            response = SESSION.put(BASE + "/device/media/" + media_id, headers={**HEADERS, "Content-Type":"image/png"}, data=handle, timeout=90)
        response.raise_for_status()
        result = response.json()
        return json.dumps({"status":"uploaded","image_url":BASE + result["url"],"bytes":result["bytes"],"expires_in_hours":24},ensure_ascii=False)


    # Share only the fixed V7 original-procedural PNG; no arbitrary paths or shell input.
    if action == "fce_share_v7_image":
        from pathlib import Path
        image_path = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports" / "environment-vrindavan-v7-original.png").resolve()
        expected_root = (Path.home() / "Freefall-Cinematic-Engine-Repo" / "exports").resolve()
        if image_path.parent != expected_root or not image_path.is_file():
            raise RuntimeError("Expected V7 image was not found at ~/Freefall-Cinematic-Engine-Repo/exports/environment-vrindavan-v7-original.png")
        size = image_path.stat().st_size
        if size <= 0 or size > 8 * 1024 * 1024:
            raise RuntimeError("V7 image is empty or exceeds the 8 MB sharing limit")
        with image_path.open("rb") as handle:
            signature = handle.read(8)
        if signature != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("The fixed V7 image is not a valid PNG")
        with image_path.open("rb") as handle:
            response = SESSION.put(BASE + "/device/fce/v7-image", headers={**HEADERS, "Content-Type": "image/png"}, data=handle, timeout=90)
        response.raise_for_status()
        result = response.json()
        return json.dumps({"status": "uploaded", "version": "V7", "bytes": result["bytes"], "expires_in_hours": 24}, ensure_ascii=False)

    # Fixed-path V8 image transfer from the isolated geometry-lab worktree.
    if action == "fce_share_v8_image":
        from pathlib import Path
        image_path = (Path.home() / "Freefall-Cinematic-Engine-V8" / "exports" / "environment-v8-test.png").resolve()
        expected_root = (Path.home() / "Freefall-Cinematic-Engine-V8" / "exports").resolve()
        if image_path.parent != expected_root or not image_path.is_file():
            raise RuntimeError("Expected V8 test image was not found")
        size = image_path.stat().st_size
        if size <= 0 or size > 8 * 1024 * 1024:
            raise RuntimeError("V8 image is empty or exceeds the 8 MB limit")
        with image_path.open("rb") as handle:
            if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("The fixed V8 image is not a valid PNG")
        with image_path.open("rb") as handle:
            response = SESSION.put(BASE + "/device/fce/v8-image", headers={**HEADERS, "Content-Type": "image/png"}, data=handle, timeout=90)
        response.raise_for_status()
        result = response.json()
        return json.dumps({"status":"uploaded","version":"V8","bytes":result["bytes"],"expires_in_hours":24},ensure_ascii=False)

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
        return json.dumps(notebooklm_companion("set_text", target="", text=value))
    # Authenticated full-user Termux command execution. Runs as the normal Termux app user, never root.
    if action.startswith("termux_shell:"):
        import base64
        from pathlib import Path
        encoded = action.split(":", 1)[1]
        try:
            payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8"))
        except Exception as exc:
            raise ValueError("Invalid Termux shell payload") from exc
        command = payload.get("command") if isinstance(payload, dict) else None
        timeout = payload.get("timeout", 120) if isinstance(payload, dict) else 120
        if not isinstance(command, str) or not command.strip() or len(command) > 8000:
            raise ValueError("Command must be 1-8000 characters")
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 1800:
            raise ValueError("Timeout must be between 1 and 1800 seconds")
        shell = shutil.which("bash") or shutil.which("sh")
        if not shell:
            raise RuntimeError("No Termux shell executable was found")
        try:
            result = subprocess.run(command, shell=True, executable=shell, cwd=str(Path.home()),
                                    capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            raise RuntimeError((stdout + "\n" + stderr + f"\nCommand timed out after {timeout}s")[-12000:]) from exc
        output = (result.stdout or "")
        if result.stderr:
            output += ("\n" if output else "") + "[stderr]\n" + result.stderr
        return json.dumps({"returncode": result.returncode, "cwd": str(Path.home()),
                           "output": output[-12000:] or "(no output)"}, ensure_ascii=False)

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
    if action == "thermal_status":
        # Read-only Android thermal-zone inventory. Never writes to sysfs.
        from pathlib import Path
        import re
        base = Path("/sys/class/thermal")
        zones = []
        if not base.is_dir():
            raise RuntimeError("Android thermal sysfs is unavailable at /sys/class/thermal")
        for zone in sorted(base.glob("thermal_zone*"))[:64]:
            try:
                label = (zone / "type").read_text(encoding="utf-8").strip()[:100]
                raw = (zone / "temp").read_text(encoding="utf-8").strip()
                if not re.fullmatch(r"-?\d+(?:\.\d+)?", raw):
                    continue
                value = float(raw)
                celsius = value / 1000.0 if abs(value) >= 1000 else value
                if not (-20 <= celsius <= 200):
                    continue
                normalized = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
                if re.search(r"(^|_)(cpu|ap|cluster)(_|$)", normalized):
                    sensor_class = "cpu_candidate"
                elif "soc" in normalized:
                    sensor_class = "soc"
                elif "gpu" in normalized:
                    sensor_class = "gpu"
                elif "battery" in normalized or "batt" in normalized:
                    sensor_class = "battery"
                else:
                    sensor_class = "other"
                zones.append({"zone": zone.name, "type": label or "unknown",
                              "temperature_c": round(celsius, 1),
                              "sensor_class": sensor_class})
            except (OSError, ValueError, PermissionError):
                continue
        cpu = [z for z in zones if z["sensor_class"] == "cpu_candidate"]
        return json.dumps({
            "status": "READ_ONLY",
            "source": "/sys/class/thermal/thermal_zone*/type and temp",
            "cpu_sensor_readings": cpu,
            "soc_sensor_readings": [z for z in zones if z["sensor_class"] == "soc"],
            "other_thermal_zones": [z for z in zones if z["sensor_class"] not in {"cpu_candidate", "soc"}],
            "cpu_sensor_found": bool(cpu),
            "note": "Sensor labels vary by Android kernel. A SoC reading is reported separately and is not relabeled as CPU temperature."
        }, ensure_ascii=False, indent=2)
    if action == "bridge_agent_update":
        # Fixed, bounded Git fast-forward update. Never cleans, resets, stashes, or runs user commands.
        from pathlib import Path
        project = (Path.home() / "chatgpt-bridge").resolve()
        expected = Path.home().resolve() / "chatgpt-bridge"
        if project != expected or not (project / ".git").exists():
            raise RuntimeError("Expected ~/chatgpt-bridge Git checkout was not found")
        def git_update(args, timeout=60):
            return subprocess.run(["git", *args], cwd=str(project), capture_output=True,
                                  text=True, timeout=timeout, check=False)
        remote = git_update(["remote", "get-url", "origin"])
        allowed_remotes = {
            "https://github.com/GAP2883/chatgpt-termux-bridge.git",
            "git@github.com:GAP2883/chatgpt-termux-bridge.git",
        }
        if remote.returncode != 0 or remote.stdout.strip().rstrip("/") not in allowed_remotes:
            raise RuntimeError("Bridge origin is not the expected GAP2883 repository; refusing update")
        for args in (["diff", "--quiet"], ["diff", "--cached", "--quiet"]):
            check = git_update(args)
            if check.returncode != 0:
                raise RuntimeError("Tracked local changes detected; update refused. Untracked files were not touched.")
        fetched = git_update(["fetch", "--no-tags", "origin", "master"], timeout=180)
        if fetched.returncode != 0:
            raise RuntimeError("Could not fetch origin/master: " + (fetched.stderr or fetched.stdout)[-1000:])
        has_master = git_update(["show-ref", "--verify", "--quiet", "refs/heads/master"])
        if has_master.returncode == 0:
            switched = git_update(["switch", "master"])
        else:
            switched = git_update(["switch", "--track", "-c", "master", "origin/master"])
        if switched.returncode != 0:
            raise RuntimeError("Could not safely switch to local master (possible untracked-file collision): " + (switched.stderr or switched.stdout)[-1000:])
        merged = git_update(["merge", "--ff-only", "origin/master"], timeout=120)
        if merged.returncode != 0:
            raise RuntimeError("Fast-forward refused; no reset or force update was attempted: " + (merged.stderr or merged.stdout)[-1000:])
        import py_compile
        try:
            py_compile.compile(str(project / "agent.py"), doraise=True)
        except py_compile.PyCompileError as exc:
            raise RuntimeError("Updated agent.py failed syntax compilation: " + str(exc)[:1000]) from exc
        head = git_update(["rev-parse", "HEAD"])
        upstream = git_update(["rev-parse", "origin/master"])
        if head.returncode != 0 or upstream.returncode != 0 or head.stdout.strip() != upstream.stdout.strip():
            raise RuntimeError("Post-update HEAD verification did not match origin/master")
        status = git_update(["status", "--short"])
        return json.dumps({
            "status": "UPDATED_NOT_RESTARTED",
            "branch": "master",
            "commit": head.stdout.strip(),
            "matches_origin_master": True,
            "agent_py_compile": "passed",
            "untracked_and_other_unstaged_files": "preserved; no clean/reset/stash was run",
            "working_tree_status": status.stdout.strip()[:2000],
            "restart_required": True,
        }, ensure_ascii=False, indent=2)
    if action == "git_status":
        result = subprocess.run(
            ["git", "status", "--short", "--branch"],
            cwd=os.path.expanduser("~/chatgpt-bridge"),
            capture_output=True, text=True, timeout=15
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr[:500])
        return result.stdout.strip() or "Working tree clean"

    # Fixed FCE v5-v8 cinematic preview. Uses the retained validated worktree,
    # a fixed local storyboard, resource gates, unique output, and full MP4 decode.
    if action == "fce_repo_render_preview":
        from pathlib import Path
        import sys
        import time
        home = Path.home().resolve()
        active = (home / "Freefall-Cinematic-Engine-Repo").resolve()
        worktree = (home / "Freefall-Cinematic-Engine-Repo-v5-v8-check").resolve()
        storyboard = active / "phone-projects" / "devotional-test" / "storyboard-light-preview.json"
        exports = active / "exports"
        if active != home / "Freefall-Cinematic-Engine-Repo" or not (active / ".git").exists():
            raise RuntimeError("Fixed FCE checkout is missing or unsafe.")
        if worktree != home / "Freefall-Cinematic-Engine-Repo-v5-v8-check" or not (worktree / ".git").exists():
            raise RuntimeError("The retained v5-v8 validation worktree is missing; refusing to create or replace it.")
        if not storyboard.is_file():
            raise RuntimeError("Fixed light-preview storyboard is missing: " + str(storyboard))
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise RuntimeError("FFmpeg and ffprobe are required; no packages will be installed automatically.")
        py = Path(sys.executable)
        exports.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        output = exports / ("fce-v5-v8-cinematic-" + stamp + ".mp4")
        if output.exists() or Path(str(output) + ".partial").exists():
            raise FileExistsError("Refusing to overwrite an existing render or partial output.")
        # Run branch tests and doctor immediately before rendering.
        tests = subprocess.run([str(py), "-m", "pytest", "-q"], cwd=str(worktree),
                               capture_output=True, text=True, timeout=360)
        if tests.returncode:
            raise RuntimeError("v5-v8 tests failed; render stopped: " + (tests.stdout + "\n" + tests.stderr)[-1600:])
        doctor = subprocess.run([str(py), "-m", "fce", "doctor", "--path", str(active)],
                                cwd=str(worktree), capture_output=True, text=True, timeout=60)
        if doctor.returncode:
            raise RuntimeError("FCE doctor blocked rendering: " + (doctor.stdout + "\n" + doctor.stderr)[-1600:])
        # Render with the v5-v8 worktree code and the existing fixed storyboard.
        render = subprocess.run([str(py), "-m", "fce", "render-production",
                                 "--storyboard", str(storyboard), "--output", str(output),
                                 "--crf", "21"], cwd=str(worktree),
                                capture_output=True, text=True, timeout=1500)
        if render.returncode:
            raise RuntimeError("FCE v5-v8 render failed safely: " + (render.stdout + "\n" + render.stderr)[-2200:])
        probe = subprocess.run([shutil.which("ffprobe"), "-v", "error",
                                "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
                                "-of", "json", str(output)], capture_output=True, text=True, timeout=45)
        if probe.returncode or output.stat().st_size < 30000:
            raise RuntimeError("Final MP4 verification failed; output retained for diagnosis.")
        meta = json.loads(probe.stdout)
        streams = meta.get("streams", [])
        if not any(x.get("codec_type") == "video" for x in streams) or not any(x.get("codec_type") == "audio" for x in streams):
            raise RuntimeError("MP4 quality gate failed: audio and video streams are both required.")
        decode = subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", str(output),
                                 "-f", "null", "-"], capture_output=True, text=True, timeout=300)
        if decode.returncode:
            raise RuntimeError("Full MP4 decode failed: " + (decode.stderr or decode.stdout)[-1000:])
        copied = False
        media = home / "storage" / "shared" / "Movies" / "Freefall"
        if media.is_dir():
            destination = media / output.name
            if destination.exists():
                raise FileExistsError("Refusing to overwrite existing Movies/Freefall output.")
            shutil.copy2(output, destination)
            copied = True
        return json.dumps({"status":"COMPLETED_AND_VERIFIED","video":str(output),
                           "copied_to_movies_freefall":str(media / output.name) if copied else None,
                           "bytes":output.stat().st_size,
                           "duration_seconds":round(float(meta.get("format",{}).get("duration",0)),3),
                           "streams":streams,"full_decode":"passed",
                           "tests":(tests.stdout.strip() or tests.stderr.strip())[-1000:],
                           "doctor":doctor.stdout[-1200:]},
                          ensure_ascii=False, indent=2)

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
                raise RuntimeError("FCE v5-v8 tests failed: " + (tests.stdout + "\n" + tests.stderr)[-2200:])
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
        return "Octop v1.0.3b12 installed in Debian PRoot. Project: /root/Octop-Android; data directory: /root/.octop. CLI help:\n" + result.stdout[-2500:]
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
    print("\n###", rel, "exists:", path.is_file())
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
            handle.write("\n")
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