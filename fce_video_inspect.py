"""Read-only metadata and decode verification for the fixed FCE motion preview."""
from __future__ import annotations
import json, shutil, subprocess
from pathlib import Path

def inspect_video():
    home = Path.home().resolve()
    project_expected = home / "Freefall-Cinematic-Engine-Repo"
    project = project_expected.resolve()
    if project != project_expected or not project.is_dir():
        raise RuntimeError("Fixed FCE project directory is missing or unsafe.")
    candidates = [
        project / "exports" / "devotional-motion-test.mp4",
        home / "storage" / "shared" / "Movies" / "Freefall" / "devotional-motion-test.mp4",
    ]
    video = next((p for p in candidates if p.is_file() and not p.is_symlink()), None)
    if video is None:
        raise FileNotFoundError("devotional-motion-test.mp4 was not found in the fixed exports or Movies/Freefall locations.")
    video = video.resolve()
    if video.stat().st_size <= 0:
        raise RuntimeError("The MP4 exists but is empty.")
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("ffprobe and ffmpeg are required for media inspection.")
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries",
         "format=filename,format_name,duration,size,bit_rate:stream=index,codec_type,codec_name,profile,width,height,pix_fmt,r_frame_rate,avg_frame_rate,sample_rate,channels,channel_layout",
         "-of", "json", str(video)],
        capture_output=True, text=True, timeout=30, check=False
    )
    if probe.returncode:
        raise RuntimeError("ffprobe could not parse the MP4: " + (probe.stderr or probe.stdout)[-1200:])
    metadata = json.loads(probe.stdout or "{}")
    streams = metadata.get("streams", [])
    if not streams or not any(s.get("codec_type") == "video" for s in streams):
        raise RuntimeError("The file has no readable video stream.")
    # Decode the entire file without writing output to verify playback integrity.
    decode = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(video), "-f", "null", "-"],
        capture_output=True, text=True, timeout=180, check=False
    )
    report = {
        "status": "PASS" if decode.returncode == 0 else "DECODE_ERRORS",
        "file": str(video),
        "size_bytes": video.stat().st_size,
        "size_mib": round(video.stat().st_size / (1024 * 1024), 3),
        "format": metadata.get("format", {}),
        "streams": streams,
        "video_stream_count": sum(s.get("codec_type") == "video" for s in streams),
        "audio_present": any(s.get("codec_type") == "audio" for s in streams),
        "decode_check": {
            "passed": decode.returncode == 0,
            "return_code": decode.returncode,
            "errors": (decode.stderr or "")[-2000:],
        },
        "read_only": True,
        "file_modified": False,
    }
    return json.dumps(report, ensure_ascii=False, indent=2)
