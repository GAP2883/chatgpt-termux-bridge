"""Bounded, safety-gated FCE preview renderer for the fixed phone repository."""
from __future__ import annotations
import json, shutil, subprocess
from pathlib import Path

def run(args, root, timeout):
    p = subprocess.run(args, cwd=str(root), capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "Command failed")[-2200:])
    return p

def resources():
    values=[]
    for f in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
        try:
            n=float(f.read_text().strip()); n=n/1000 if abs(n)>200 else n
            if -10 <= n <= 150: values.append(n)
        except (OSError, ValueError): pass
    available=None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                available=int(line.split()[1])/1024; break
    except (OSError, ValueError, IndexError): pass
    disk=shutil.disk_usage(Path.home()).free/(1024*1024)
    return {"max_temperature_c":round(max(values),1) if values else None,
            "available_ram_mb":round(available,1) if available is not None else None,
            "free_storage_mb":round(disk,1)}

def gate():
    r=resources()
    if r["max_temperature_c"] is None: raise RuntimeError("Thermal sensors unavailable; render refused.")
    if r["max_temperature_c"] >= 55: raise RuntimeError(f"Render paused for cooling: phone max temperature {r['max_temperature_c']}°C; limit 55°C.")
    if r["available_ram_mb"] is None or r["available_ram_mb"] < 900: raise RuntimeError(f"Render paused: at least 900 MB free RAM required; found {r['available_ram_mb']} MB.")
    if r["free_storage_mb"] < 1024: raise RuntimeError("Render paused: at least 1 GB free storage required.")
    return r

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
    before=gate()
    doctor=run([str(py),"-m","fce","doctor","--path",str(exports)],root,60)
    after_doctor=gate()
    tests=run([str(py),"-m","pytest","-q"],root,240)
    before_render=gate()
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
