"""Bounded, safety-gated FCE preview renderer for the fixed phone repository."""
from __future__ import annotations
import json, shutil, subprocess
from pathlib import Path

def run(args, root, timeout):
    p = subprocess.run(args, cwd=str(root), capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "Command failed")[-2200:])
    return p

def resources(exports):
    # Reuse FCE's Qualcomm-aware thermal sensor filtering and configured limits.
    from fce.safety import inspect_resources, enforce_render_safety
    report=inspect_resources(exports)
    enforce_render_safety(exports)
    ram=report.get("ram_available_mib")
    if ram is None or ram < 900:
        raise RuntimeError(f"Render paused: at least 900 MiB free RAM required; found {ram} MiB.")
    return {"max_temperature_c":report.get("max_temperature_c"),
            "available_ram_mb":ram,"free_storage_mb":report.get("disk_free_gib",0)*1024}

def gate(exports):
    return resources(exports)

def render_preview():
    home=Path.home().resolve()
    expected=home/"Freefall-Cinematic-Engine-Repo"
    root=expected.resolve()
    if root != expected or not root.is_dir() or not (root/".git").is_dir():
        raise RuntimeError("Fixed ~/Freefall-Cinematic-Engine-Repo Git clone not found.")
    py=root/".venv"/"bin"/"python"
    if not py.is_file(): raise RuntimeError("FCE virtualenv missing; setup is not performed automatically.")
    storyboard=root/"phone-projects"/"devotional-test"/"storyboard-light-preview.json"
    if not storyboard.is_file() or storyboard.is_symlink() or storyboard.stat().st_size>524288:
        raise RuntimeError("Fixed light-preview storyboard missing or unsafe.")
    plan=json.loads(storyboard.read_text(encoding="utf-8"))
    if not isinstance(plan,dict) or not isinstance(plan.get("scenes"),list) or not plan["scenes"]:
        raise RuntimeError("Preview storyboard has no valid scenes.")
    exports=root/"exports"; exports.mkdir(exist_ok=True)
    output=exports/"devotional-motion-test.mp4"
    if output.exists(): raise FileExistsError("Refusing to overwrite exports/devotional-motion-test.mp4.")
    before=gate(exports)
    doctor=run([str(py),"-m","fce","doctor","--path",str(exports)],root,60)
    after_doctor=gate(exports)
    tests=run([str(py),"-m","pytest","-q"],root,240)
    before_render=gate(exports)
    render=run([str(py),"-m","fce","render-production","--storyboard",str(storyboard),"--output",str(output),"--crf","28"],root,1800)
    if not output.is_file() or output.stat().st_size<30000: raise RuntimeError("MP4 missing or too small after render.")
    probe=run(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_name,width,height,r_frame_rate","-of","json",str(output)],root,30)
    metadata=json.loads(probe.stdout or "{}")
    shared=Path.home()/"storage"/"shared"/"Movies"/"Freefall"; copied=None
    if shared.is_dir():
        dest=shared/output.name
        if dest.exists(): raise FileExistsError("Render complete; refusing to overwrite existing Movies/Freefall copy.")
        shutil.copy2(output,dest); copied=str(dest)
    return json.dumps({"status":"COMPLETED","output":str(output),"bytes":output.stat().st_size,
        "ffprobe":metadata,"resources_before":before,"resources_after_doctor":after_doctor,
        "resources_before_render":before_render,"tests":tests.stdout.strip()[-1000:],
        "doctor":doctor.stdout.strip()[-1000:],"render":render.stdout.strip()[-1800:],
        "shared_copy":copied,"original_storyboard_modified":False,"existing_outputs_overwritten":False},
        ensure_ascii=False,indent=2)


def render_cinematic_preview():
    """Render the updated cinematic storyboard to a new fixed, non-overwriting filename."""
    home = Path.home().resolve()
    expected = home / "Freefall-Cinematic-Engine-Repo"
    root = expected.resolve()
    if root != expected or not root.is_dir() or not (root / ".git").is_dir():
        raise RuntimeError("Fixed ~/Freefall-Cinematic-Engine-Repo Git clone not found.")
    py = root / ".venv" / "bin" / "python"
    if not py.is_file():
        raise RuntimeError("FCE virtualenv missing; setup is not performed automatically.")
    storyboard = root / "phone-projects" / "devotional-test" / "storyboard-light-preview.json"
    if not storyboard.is_file() or storyboard.is_symlink() or storyboard.stat().st_size > 524288:
        raise RuntimeError("Fixed light-preview storyboard missing or unsafe.")
    plan = json.loads(storyboard.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise RuntimeError("Preview storyboard has no valid scenes.")
    exports = root / "exports"
    exports.mkdir(exist_ok=True)
    output = exports / "devotional-cinematic-v2.mp4"
    if output.exists() or output.is_symlink():
        raise FileExistsError("Refusing to overwrite exports/devotional-cinematic-v2.mp4.")

    before = gate(exports)
    doctor = run([str(py), "-m", "fce", "doctor", "--path", str(exports)], root, 60)
    after_doctor = gate(exports)
    tests = run([str(py), "-m", "pytest", "-q"], root, 240)
    before_render = gate(exports)
    render = run([str(py), "-m", "fce", "render-production", "--storyboard",
                  str(storyboard), "--output", str(output), "--crf", "28"], root, 1800)
    if not output.is_file() or output.is_symlink() or output.stat().st_size < 30000:
        raise RuntimeError("MP4 missing, unsafe, or too small after render.")
    probe = run(["ffprobe", "-v", "error", "-show_entries",
                 "format=duration,size:stream=codec_name,width,height,r_frame_rate",
                 "-of", "json", str(output)], root, 30)
    metadata = json.loads(probe.stdout or "{}")
    decode = subprocess.run(["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"],
                            cwd=str(root), capture_output=True, text=True, timeout=240)
    if decode.returncode != 0:
        raise RuntimeError("Rendered MP4 failed full decode: " + (decode.stderr or decode.stdout)[-1200:])

    shared = home / "storage" / "shared" / "Movies" / "Freefall"
    copied = None
    copy_note = "Movies/Freefall folder unavailable; export remains in project."
    if shared.is_dir():
        dest = shared / output.name
        if not dest.exists() and not dest.is_symlink():
            shutil.copy2(output, dest)
            copied = str(dest)
            copy_note = "Copied to Movies/Freefall."
        else:
            copy_note = "Existing Movies/Freefall filename preserved; project export was not overwritten."
    return json.dumps({
        "status": "COMPLETED", "output": str(output), "bytes": output.stat().st_size,
        "ffprobe": metadata, "full_decode": "PASS", "resources_before": before,
        "resources_after_doctor": after_doctor, "resources_before_render": before_render,
        "tests": tests.stdout.strip()[-1200:], "doctor": doctor.stdout.strip()[-1200:],
        "render": render.stdout.strip()[-1800:], "shared_copy": copied,
        "shared_copy_note": copy_note, "original_storyboard_modified": False,
        "existing_outputs_overwritten": False
    }, ensure_ascii=False, indent=2)


def render_cinematic_preview_v3():
    """Render the v3 cinematic storyboard to a new fixed, non-overwriting filename."""
    home = Path.home().resolve()
    expected = home / "Freefall-Cinematic-Engine-Repo"
    root = expected.resolve()
    if root != expected or not root.is_dir() or not (root / ".git").is_dir():
        raise RuntimeError("Fixed ~/Freefall-Cinematic-Engine-Repo Git clone not found.")
    py = root / ".venv" / "bin" / "python"
    if not py.is_file():
        raise RuntimeError("FCE virtualenv missing; setup is not performed automatically.")
    storyboard = root / "phone-projects" / "devotional-test" / "storyboard-light-preview.json"
    if not storyboard.is_file() or storyboard.is_symlink() or storyboard.stat().st_size > 524288:
        raise RuntimeError("Fixed light-preview storyboard missing or unsafe.")
    plan = json.loads(storyboard.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise RuntimeError("Preview storyboard has no valid scenes.")
    exports = root / "exports"
    exports.mkdir(exist_ok=True)
    output = exports / "devotional-cinematic-v3.mp4"
    if output.exists() or output.is_symlink():
        raise FileExistsError("Refusing to overwrite exports/devotional-cinematic-v3.mp4.")

    before = gate(exports)
    doctor = run([str(py), "-m", "fce", "doctor", "--path", str(exports)], root, 60)
    after_doctor = gate(exports)
    tests = run([str(py), "-m", "pytest", "-q"], root, 240)
    before_render = gate(exports)
    render = run([str(py), "-m", "fce", "render-production", "--storyboard",
                  str(storyboard), "--output", str(output), "--crf", "28"], root, 1800)
    if not output.is_file() or output.is_symlink() or output.stat().st_size < 30000:
        raise RuntimeError("MP4 missing, unsafe, or too small after render.")
    probe = run(["ffprobe", "-v", "error", "-show_entries",
                 "format=duration,size:stream=codec_name,width,height,r_frame_rate",
                 "-of", "json", str(output)], root, 30)
    metadata = json.loads(probe.stdout or "{}")
    decode = subprocess.run(["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"],
                            cwd=str(root), capture_output=True, text=True, timeout=240)
    if decode.returncode != 0:
        raise RuntimeError("Rendered MP4 failed full decode: " + (decode.stderr or decode.stdout)[-1200:])

    shared = home / "storage" / "shared" / "Movies" / "Freefall"
    copied = None
    copy_note = "Movies/Freefall folder unavailable; export remains in project."
    if shared.is_dir():
        dest = shared / output.name
        if not dest.exists() and not dest.is_symlink():
            shutil.copy2(output, dest)
            copied = str(dest)
            copy_note = "Copied to Movies/Freefall."
        else:
            copy_note = "Existing Movies/Freefall filename preserved; project export was not overwritten."
    return json.dumps({
        "status": "COMPLETED", "output": str(output), "bytes": output.stat().st_size,
        "ffprobe": metadata, "full_decode": "PASS", "resources_before": before,
        "resources_after_doctor": after_doctor, "resources_before_render": before_render,
        "tests": tests.stdout.strip()[-1200:], "doctor": doctor.stdout.strip()[-1200:],
        "render": render.stdout.strip()[-1800:], "shared_copy": copied,
        "shared_copy_note": copy_note, "original_storyboard_modified": False,
        "existing_outputs_overwritten": False
    }, ensure_ascii=False, indent=2)
