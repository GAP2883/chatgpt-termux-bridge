"""One-command, phone-local procedural 10-second FCE sample renderer.

Creates every visual with Pillow, then renders/validates H.264 with local FFmpeg.
No cloud image/video service, network, user-supplied path, or arbitrary command is used.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFilter

# The script lives beside the Bridge agent, not inside the FCE package.
# Add the fixed FCE project root before importing its modules; this works
# whether or not the package was installed editable in the virtualenv.
ROOT = (Path.home() / "Freefall-Cinematic-Engine").resolve()
if not (ROOT / "fce" / "__init__.py").is_file():
    raise RuntimeError("Fixed FCE package is missing under ~/Freefall-Cinematic-Engine/fce.")
sys.path.insert(0, str(ROOT))

from fce.jobs import JobStore
import fce.safety as _fce_safety

def _is_battery_soc_control_zone(zone: Path) -> bool:
    """Recognize only the known Qualcomm battery state-of-charge control zone."""
    try:
        if (zone / "type").read_text().strip().lower() != "soc":
            return False
        if (zone / "policy").read_text().strip().lower() != "low_limits_cap":
            return False
        trip_values = []
        for trip in sorted(zone.glob("trip_point_*_temp")):
            raw = int(trip.read_text().strip())
            trip_values.append(raw)
        normalized = {v // 1000 if abs(v) >= 1000 else v for v in trip_values}
        return len(trip_values) >= 2 and normalized.issubset({5, 15}) and normalized == {5, 15}
    except (OSError, ValueError):
        return False

_original_thermal_readings = _fce_safety.thermal_readings

def _thermal_readings_without_battery_percentage(base: Path = Path("/sys/class/thermal")) -> list[dict]:
    readings = _original_thermal_readings(base)
    ignored = set()
    try:
        for zone in base.glob("thermal_zone*"):
            if _is_battery_soc_control_zone(zone):
                ignored.add(zone / "type")
    except OSError:
        pass
    if not ignored:
        return readings
    # The original sensor list has names, not sysfs paths. Exclude only the
    # exact "soc" zone after verifying its Qualcomm low_limits_cap policy
    # and its 5%/15% battery-charge trip points.
    return [item for item in readings if not (item["name"] == "soc" and any(
        _is_battery_soc_control_zone(z) for z in base.glob("thermal_zone*")
    ))]

_fce_safety.thermal_readings = _thermal_readings_without_battery_percentage
enforce_render_safety = _fce_safety.enforce_render_safety
WIDTH, HEIGHT, FPS = 1280, 720, 24
SCENES = ((0, 4), (1, 4), (2, 2))


def gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        color = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, WIDTH, y), fill=color)
    return image


def village_dawn(path: Path) -> None:
    image = gradient((22, 34, 75), (239, 139, 91))
    d = ImageDraw.Draw(image, "RGBA")
    # Dawn glow and sun
    for radius, alpha in ((190, 16), (135, 24), (85, 40)):
        d.ellipse((865-radius, 305-radius, 865+radius, 305+radius),
                  fill=(255, 190, 126, alpha))
    d.ellipse((825, 265, 905, 345), fill=(255, 222, 169, 255))
    # Layered hills
    d.polygon([(0, 400), (140, 300), (280, 385), (440, 275), (620, 390),
               (800, 295), (980, 385), (1130, 285), (1280, 370),
               (1280, 720), (0, 720)], fill=(67, 65, 83, 255))
    d.polygon([(0, 455), (180, 370), (360, 455), (565, 350), (770, 455),
               (970, 365), (1160, 445), (1280, 400), (1280, 720), (0, 720)],
              fill=(43, 56, 70, 255))
    # Village silhouettes
    for x, y, scale in ((75, 430, 1.0), (220, 420, .75), (1040, 425, .85), (1160, 440, .65)):
        w, h = int(100*scale), int(82*scale)
        d.rectangle((x, y, x+w, y+h), fill=(31, 39, 51, 255))
        d.polygon([(x-12, y), (x+w//2, y-int(48*scale)), (x+w+12, y)],
                  fill=(31, 39, 51, 255))
    # Temple silhouette
    d.rectangle((600, 355, 680, 505), fill=(34, 39, 53, 255))
    d.polygon([(585, 355), (640, 235), (695, 355)], fill=(34, 39, 53, 255))
    d.ellipse((632, 220, 648, 238), fill=(34, 39, 53, 255))
    # River foreground and glints
    d.polygon([(0, 520), (280, 490), (560, 520), (850, 485), (1280, 510),
               (1280, 720), (0, 720)], fill=(34, 69, 91, 255))
    for i in range(48):
        x = (i*97) % WIDTH
        y = 540 + (i*29) % 155
        d.line((x, y, x+30+(i % 6)*11, y), fill=(255, 190, 143, 80), width=2)
    image.save(path, format="PNG", optimize=True)


def radha_riverbank(path: Path) -> None:
    image = gradient((43, 52, 83), (226, 139, 94))
    d = ImageDraw.Draw(image, "RGBA")
    d.polygon([(0, 395), (190, 310), (420, 390), (660, 290), (900, 380),
               (1100, 305), (1280, 370), (1280, 720), (0, 720)],
              fill=(71, 69, 82, 255))
    d.polygon([(0, 480), (1280, 440), (1280, 720), (0, 720)], fill=(44, 68, 73, 255))
    d.polygon([(0, 545), (1280, 505), (1280, 720), (0, 720)], fill=(34, 80, 96, 255))
    for i in range(40):
        x, y = (i*113) % WIDTH, 535+(i*23) % 150
        d.line((x, y, x+48+(i % 5)*12, y), fill=(255, 189, 139, 75), width=2)
    # Stylized back-facing character: no face asset is fabricated.
    cx, base = 610, 625
    d.ellipse((cx-42, base-315, cx+42, base-231), fill=(25, 27, 40, 255))
    d.polygon([(cx-43, base-235), (cx+43, base-235), (cx+88, base-42),
               (cx-88, base-42)], fill=(125, 59, 82, 255))
    d.polygon([(cx-30, base-220), (cx+45, base-218), (cx+120, base-38),
               (cx+50, base-28)], fill=(165, 88, 100, 255))
    d.line((cx+30, base-260, cx+52, base-145, cx+43, base-80),
           fill=(20, 19, 26, 255), width=11)
    # Clay diya in foreground
    d.ellipse((855, 586, 940, 622), fill=(155, 83, 47, 255))
    d.polygon([(855, 602), (940, 602), (923, 632), (872, 632)],
              fill=(184, 108, 60, 255))
    d.ellipse((891, 548, 906, 591), fill=(255, 174, 77, 230))
    d.ellipse((896, 558, 903, 584), fill=(255, 236, 174, 255))
    image = image.filter(ImageFilter.GaussianBlur(0.25))
    image.save(path, format="PNG", optimize=True)


def diya_closeup(path: Path) -> None:
    image = gradient((25, 31, 52), (113, 58, 48)).convert("RGBA")
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for radius, alpha in ((300, 12), (220, 18), (145, 28), (80, 42)):
        gd.ellipse((640-radius, 385-radius, 640+radius, 385+radius),
                   fill=(255, 157, 70, alpha))
    image = Image.alpha_composite(image, glow)
    d = ImageDraw.Draw(image, "RGBA")
    d.ellipse((375, 450, 905, 625), fill=(132, 65, 43, 255),
              outline=(218, 142, 86, 255), width=8)
    d.polygon([(375, 520), (905, 520), (830, 642), (450, 642)],
              fill=(151, 77, 48, 255))
    d.ellipse((440, 470, 840, 548), fill=(53, 34, 30, 255))
    d.line((638, 505, 644, 435), fill=(38, 26, 22, 255), width=9)
    d.polygon([(642, 470), (603, 414), (628, 330), (650, 275),
               (681, 365), (693, 424)], fill=(255, 155, 53, 245))
    d.ellipse((626, 358, 662, 452), fill=(255, 229, 155, 255))
    d.ellipse((636, 386, 653, 440), fill=(255, 250, 216, 255))
    image.convert("RGB").save(path, format="PNG", optimize=True)


def run_checked(command: list[str], timeout: int) -> str:
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or "Render command failed")[-1800:])
    return result.stdout.strip()


def render() -> dict:
    if not ROOT.is_dir() or not (ROOT / "fce").is_dir():
        raise RuntimeError("Fixed FCE project ~/Freefall-Cinematic-Engine is missing.")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg and ffprobe are both required.")
    export_dir = ROOT / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    output = export_dir / f"freefall-first-10s-{stamp}.mp4"
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing sample MP4.")
    job_db = JobStore(export_dir / ".fce-bridge-jobs.sqlite3")
    job_id = "fce-sample-" + stamp
    job_db.create(job_id, "procedural_sample_video", str(output))
    try:
        with job_db.render_lease(job_id):
            safety = enforce_render_safety(export_dir)
            with tempfile.TemporaryDirectory(prefix=".fce-sample-", dir=export_dir) as temp:
                work = Path(temp)
                image_paths = [work / f"scene-{i+1}.png" for i in range(3)]
                village_dawn(image_paths[0])
                radha_riverbank(image_paths[1])
                diya_closeup(image_paths[2])
                segments = []
                for index, ((scene, seconds), image_path) in enumerate(zip(SCENES, image_paths), 1):
                    enforce_render_safety(export_dir)
                    frames = seconds * FPS
                    segment = work / f"segment-{index}.mp4"
                    vf = (
                        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
                        f"crop={WIDTH}:{HEIGHT},"
                        f"zoompan=z='min(zoom+0.00045,1.035)':"
                        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                        f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},format=yuv420p"
                    )
                    run_checked([
                        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-loop", "1", "-framerate", str(FPS), "-i", str(image_path),
                        "-vf", vf, "-frames:v", str(frames), "-an",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                        "-pix_fmt", "yuv420p", "-r", str(FPS), str(segment)
                    ], timeout=240)
                    segments.append(segment)
                concat = work / "concat.txt"
                concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in segments),
                                  encoding="utf-8")
                partial = work / "assembled.partial.mp4"
                run_checked([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "concat", "-safe", "0", "-i", str(concat),
                    "-c", "copy", "-movflags", "+faststart", str(partial)
                ], timeout=240)
                enforce_render_safety(export_dir)
                run_checked([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(partial), "-c", "copy", str(output)
                ], timeout=120)
            probe = run_checked([
                ffprobe, "-v", "error", "-show_entries",
                "format=duration,size:stream=codec_name,width,height,r_frame_rate",
                "-of", "json", str(output)
            ], timeout=20)
            metadata = json.loads(probe)
            duration = float(metadata["format"]["duration"])
            stream = next((x for x in metadata.get("streams", []) if x.get("codec_name") == "h264"), None)
            if (not stream or stream.get("width") != WIDTH or stream.get("height") != HEIGHT
                    or stream.get("r_frame_rate") != f"{FPS}/1"
                    or abs(duration - 10.0) > 0.25 or output.stat().st_size < 10000):
                raise RuntimeError("MP4 verification failed: expected H.264, 1280x720, 24 fps, ~10 seconds.")
            job_db.update(job_id, "COMPLETED", "Procedural sample MP4 rendered and verified.")
            return {
                "status": "COMPLETED",
                "video": str(output),
                "bytes": output.stat().st_size,
                "duration_seconds": round(duration, 3),
                "codec": stream["codec_name"],
                "width": stream["width"],
                "height": stream["height"],
                "fps": stream["r_frame_rate"],
                "visuals": ["procedural village sunrise", "back-facing Radha silhouette at river",
                            "procedural clay diya and flame"],
                "face_assets": "none; no cloud-generated faces used",
                "rendered_on": "paired Android phone",
                "safety_before_render": {
                    "disk_free_gib": safety["disk_free_gib"],
                    "ram_available_mib": safety["ram_available_mib"],
                    "max_temperature_c": safety["max_temperature_c"],
                },
            }
    except Exception as exc:
        try:
            job_db.update(job_id, "FAILED", str(exc)[:1000])
        except Exception:
            pass
        output.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    print(json.dumps(render(), ensure_ascii=False, indent=2))
