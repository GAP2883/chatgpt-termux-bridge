# ChatGPT Termux Bridge — secure phone agent

This repository contains the HTTPS bridge server and the paired Android Termux polling agent. The phone agent uses a fixed action allowlist; it does not provide general-purpose shell execution.

## Security model
- The phone agent makes outbound HTTPS requests; no inbound phone port is required.
- ChatGPT and the phone use separate secrets: `BRIDGE_API_KEY` and `DEVICE_TOKEN`.
- Unknown actions are rejected by the phone agent.
- The bridge exposes only fixed, explicitly implemented actions. It does not expose an arbitrary shell-command tool or command-string action.
- The Octop installer is a dedicated fixed action. It does not accept shell commands and does not modify the separate Freefall project.
- Keep all secrets private. Never commit `.env`, tokens, or credentials.

## Termux agent setup and startup

Install Python and start the agent from Termux:

```bash
pkg update
pkg install python termux-api -y
mkdir -p ~/chatgpt-bridge
cd ~/chatgpt-bridge
python -m pip install requests
python ~/chatgpt-bridge/agent.py
```

**Agent startup command to use after setup:**

```bash
cd ~/chatgpt-bridge
python -m pip install requests
python ~/chatgpt-bridge/agent.py
```

The agent requires the existing environment variables `BRIDGE_URL` (HTTPS URL of the deployed bridge) and `DEVICE_TOKEN`. They must already be configured in the Termux environment; do not put their values in this repository or in chat. Keep Termux running while you want the phone connected.

## Deploy the bridge server

Build command:

```bash
pip install -r requirements.txt
```

Start command:

```bash
uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}
```

Configure these environment variables in the hosting provider:
- `BRIDGE_API_KEY`: ChatGPT-side authentication secret
- `DEVICE_TOKEN`: phone-agent authentication secret
- `MCP_PATH_SECRET`: secret path segment protecting the MCP endpoint
- `DB_PATH`: persistent database path when persistent storage is available

Use HTTPS only. Do not commit secrets.

## Octop Android setup

The dedicated `octop_setup` action installs the pinned **Octop v1.0.3b12** release on the paired phone inside Debian PRoot (not native Termux and not Docker).

- Debian project directory: `/root/Octop-Android`
- Octop data directory: `/root/.octop`
- Python runtime: 3.12, managed with `uv`
- Installer creates a virtual environment at `/root/Octop-Android/.venv`
- The installer is a fixed allowlisted action; it accepts no arbitrary command input.
- This setup is separate from `~/Freefall-Android-Work`; Freefall files are not changed.

After the bridge and phone agent are updated and running, invoke the bridge's `octop_setup` action to start installation. Installation is not considered complete until the phone agent reports success.

## Allowlisted actions

The phone agent currently implements:
- `battery_status`
- `device_time`
- `storage_summary`
- `notify_test`
- `git_status`
- `freefall_repo_inspect` (read-only status and metadata for the fixed `~/Freefall-Brain` clone; no arbitrary paths or commands)
- `freefall_android_bootstrap` (fixed scaffold; existing files are not overwritten)
- `octop_setup` (fixed Debian PRoot installer)
- My Mobile Render Cloud health, diagnostics, configured service listing, logs, and allowlisted start/stop/restart controls

The phone agent accepts only the fixed actions listed above. Do not add a general-purpose shell action to the bridge.


## My Mobile Render Cloud actions

When `~/my-mobile-render-cloud` is installed on the paired phone and its local dashboard API is listening on `127.0.0.1:8765`, the Bridge exposes fixed actions:
- `mobile_render_health` and `mobile_render_diagnostics`
- `mobile_render_services`
- `mobile_render_start`, `mobile_render_stop`, and `mobile_render_restart` for a configured service name
- `mobile_render_logs` for a configured service name (last 100 lines)

Service names are validated against `config/services.json`. These actions call only fixed loopback API paths and do not accept shell commands, arbitrary paths, hosts, or ports. The dashboard API must be running separately; these actions do not start or repair the dashboard itself.

## NotebookLM Android controls

The bridge includes fixed, allowlisted Android ADB actions for the NotebookLM workflow:
- `notebooklm_android_status`: reports the connected ADB device, Android version/model, and checks the fixed NotebookLM package identifier.
- `notebooklm_open`: launches only the fixed NotebookLM package `com.google.android.apps.labs.language.tailwind` when installed.
- `notebooklm_screen_dump`: returns the current UIAutomator hierarchy as text (read-only).
- `notebooklm_screenshot`: saves a screenshot to `~/notebooklm-video-automation/output/notebooklm-screen.png` on the phone.
- `notebooklm_back`: sends the Android Back key.

These actions require Android platform-tools (`adb`) installed in Termux and a connected, authorized wireless-debugging device. They do not accept shell text, arbitrary package names, arbitrary file paths, or remote hosts. Screen automation can be brittle, and NotebookLM does not expose a supported public API for generating Video Overviews; UI actions must be tested against the installed app and may require the user to complete sign-in or verification manually.

## Operational notes

Android battery optimization may stop Termux in the background. Review device battery settings if the agent disconnects. This is a prototype; retain TLS, audit job outcomes, protect secrets, and use persistent storage for the bridge database where possible.
