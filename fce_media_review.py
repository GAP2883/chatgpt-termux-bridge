"""Read-only contact sheet and audio diagnostics for the fixed FCE preview."""
from __future__ import annotations
import base64, json, math, re, shutil, subprocess, tempfile
from pathlib import Path

def review_video():
    home = Path.home().resolve()
    expected = home / "Freefall-Cinematic-Engine-Repo"
    root = expected.resolve()
    if root != expected or not root.is_dir():
        raise RuntimeError("Fixed FCE project directory is missing or unsafe.")
    candidates = [
        root / "exports" / "devotional-motion-test.mp4",
        home / "storage" / "shared" / "Movies" / "Freefall" / "devotional-motion-test.mp4",
    ]
    video = next((p for p in candidates if p.is_file() and not p.is_symlink()), None)
    if video is None:
        raise FileNotFoundError("devotional-motion-test.mp4 was not found in the fixed exports or Movies/Freefall locations.")
    video = video.resolve()
    if not video.is_relative_to(root) and not video.is_relative_to(home / "storage" / "shared" / "Movies" / "Freefall"):
        raise RuntimeError("Resolved video path is outside the fixed allowlist.")
    if video.stat().st_size <= 0:
        raise RuntimeError("The MP4 is empty.")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe are required.")
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries",
         "format=duration,size:stream=index,codec_type,codec_name,width,height,start_time,duration,sample_rate,channels",
         "-of", "json", str(video)],
        capture_output=True, text=True, timeout=30, check=False)
    if probe.returncode:
        raise RuntimeError("ffprobe failed: " + (probe.stderr or probe.stdout)[-800:])
    meta = json.loads(probe.stdout or "{}")
    streams = meta.get("streams", [])
    v = next((x for x in streams if x.get("codec_type") == "video"), None)
    a = next((x for x in streams if x.get("codec_type") == "audio"), None)
    if not v:
        raise RuntimeError("No video stream found.")
    duration = float((meta.get("format") or {}).get("duration") or v.get("duration") or 0)
    if duration <= 0:
        raise RuntimeError("Could not determine a positive video duration.")
    # Six representative frames, generated only in a temporary directory.
    rate = min(1.0, max(0.05, 6.0 / duration))
    timestamps = [round(duration * (i + 0.5) / 6, 2) for i in range(6)]
    with tempfile.TemporaryDirectory(prefix="fce-media-review-") as td:
        sheet = Path(td) / "contact-sheet.jpg"
        vf = f"fps={rate:.8f},scale=240:-2:flags=bilinear,tile=3x2"
        frame = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(video),
             "-vf", vf, "-frames:v", "1", "-q:v", "10", "-y", str(sheet)],
            capture_output=True, text=True, timeout=90, check=False)
        if frame.returncode or not sheet.is_file():
            raise RuntimeError("Could not extract contact sheet: " + (frame.stderr or "")[-700:])
        image_bytes = sheet.read_bytes()
        if len(image_bytes) > 160000:
            # Re-encode at smaller dimensions/quality if the first image is unusually large.
            smaller = Path(td) / "contact-sheet-small.jpg"
            retry = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(video),
                 "-vf", f"fps={rate:.8f},scale=180:-2,tile=3x2",
                 "-frames:v", "1", "-q:v", "15", "-y", str(smaller)],
                capture_output=True, text=True, timeout=90, check=False)
            if retry.returncode or not smaller.is_file():
                raise RuntimeError("Contact sheet exceeded size cap and could not be reduced.")
            image_bytes = smaller.read_bytes()
        if len(image_bytes) > 160000:
            raise RuntimeError("Contact sheet exceeds the safe transfer limit.")
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
    audio_report = {"present": bool(a)}
    if a:
        audio = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostats", "-i", str(video),
             "-map", "0:a:0", "-af", "volumedetect,silencedetect=noise=-45dB:d=0.25",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=90, check=False)
        log = (audio.stderr or "")[-12000:]
        def number(pattern):
            m = re.search(pattern, log)
            return float(m.group(1)) if m else None
        silences = []
        starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
        ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)]
        for i, start in enumerate(starts):
            end = ends[i] if i < len(ends) else None
            silences.append({"start_s": round(start, 3), "end_s": round(end, 3) if end is not None else None,
                             "duration_s": round(end-start, 3) if end is not None else None})
        audio_report.update({
            "analysis_passed": audio.returncode == 0,
            "mean_volume_db": number(r"mean_volume: (-?[0-9.]+) dB"),
            "max_volume_db": number(r"max_volume: (-?[0-9.]+) dB"),
            "silence_below_minus_45db": silences,
            "analysis_errors": (audio.stderr or "")[-500:] if audio.returncode else ""
        })
    def as_float(x):
        try: return float(x)
        except (TypeError, ValueError): return None
    vstart, astart = as_float(v.get("start_time")), as_float(a.get("start_time")) if a else None
    vdur, adur = as_float(v.get("duration")), as_float(a.get("duration")) if a else None
    report = {
        "status": "PASS",
        "file": str(video),
        "duration_s": round(duration, 3),
        "video": {k: v.get(k) for k in ("codec_name", "width", "height", "start_time", "duration")},
        "audio": {**audio_report, **({k: a.get(k) for k in ("codec_name", "sample_rate", "channels", "start_time", "duration")} if a else {})},
        "timing": {
            "start_offset_s": round(abs(vstart-astart), 4) if vstart is not None and astart is not None else None,
            "stream_duration_difference_s": round(abs(vdur-adur), 4) if vdur is not None and adur is not None else None,
            "note": "Stream timing comparison is a diagnostic, not a perceptual lip-sync test."
        },
        "contact_sheet": {"format": "jpeg", "bytes": len(image_bytes), "timestamps_s": timestamps,
                          "base64": image_b64},
        "read_only": True,
        "source_file_modified": False,
        "temporary_files_cleaned": True
    }
    return json.dumps(report, ensure_ascii=False, separators=(",", ":"))
