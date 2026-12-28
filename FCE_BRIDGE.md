# FCE Bridge integration

This bridge exposes a fixed, authenticated production workflow for the
existing `~/Freefall-Cinematic-Engine` project. It does not add arbitrary
shell execution, accept caller-supplied paths, or bypass FCE safety checks.

## Operations

- `fce_phone_doctor`: read-only FCE dependency/resource report.
- `fce_storyboard_send(project_slug, storyboard_json)`: transfer and validate
  a director-authored `fce.storyboard.v1` JSON payload (maximum 512 KB) in an
  existing project folder. Existing files are never overwritten.
- `fce_sample_video`: one-command, 10-second local sample production. The
  phone agent runs the bundled `fce_sample_video.py` with the fixed FCE
  virtualenv Python. The script creates three procedural scenes with Pillow,
  runs the existing FCE disk/RAM/thermal safety guard, serializes the render
  with the FCE SQLite render lease, renders H.264 using local FFmpeg, and
  verifies codec, dimensions, frame rate and duration with ffprobe. The MP4
  is saved under `~/Freefall-Cinematic-Engine/exports/`.

## Sample content and limitations

The sample is a procedural village sunrise, a back-facing Radha silhouette
at the river, and a close-up clay diya/flame. It intentionally contains no
photorealistic face asset: no cloud image/video generation is used. It is a
technical first sample, not the finished eight-shot devotional film. It has
no dialogue, narration, music, or subtitles.

The phone agent uses a fixed project root and fixed Python/script paths.
No shell text, arbitrary paths, commands, hosts, or ports are accepted.
Render limits are fixed at 1280x720, 24 fps, 10 seconds, one render at a time.
Existing project source and previous exports are not overwritten.
