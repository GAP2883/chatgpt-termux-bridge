# FCE Bridge integration

This change adds fixed, authenticated bridge operations for the existing
`~/Freefall-Cinematic-Engine` project. It does not add arbitrary shell
execution and does not deploy or render automatically.

## Added operations

- `fce_phone_doctor`: read-only FCE dependency/resource report.
- `fce_storyboard_send(project_slug, storyboard_json)`: transfer a
  `fce.storyboard.v1` JSON payload (maximum 512 KB) to an existing project
  under `~/Freefall-Cinematic-Engine/projects/<slug>`. The phone writes a
  uniquely named file and runs the installed `fce_storyboard validate`
  command. Existing files are never overwritten.

The phone agent uses a fixed project root and fixed Python module invocations.
Project slugs are strictly allowlisted. No shell text, arbitrary paths,
commands, hosts, or ports are accepted.

## Not enabled yet

Storyboard rendering and video retrieval are intentionally not exposed in
this bridge patch. The current FCE renderer only supports a single still image
demo; a multi-shot renderer and verified output-transfer flow must be built
and tested before a remote render action can be enabled.
