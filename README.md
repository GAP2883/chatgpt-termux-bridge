# ChatGPT Termux Bridge — secure MVP

This starter project is the cloud-bridge backend and the Termux phone agent.
It is **not an APK yet**. It establishes the secure command path first:

ChatGPT Custom GPT Action -> your HTTPS relay -> Termux agent (outbound polling) -> allowlisted Termux API command.

The current ChatGPT conversation cannot directly connect to a phone just because this software is installed. To use ChatGPT with the relay, deploy the server and configure a Custom GPT Action using `openapi.yaml`.

## Security model
- No arbitrary shell execution.
- The agent only accepts named actions in `agent.py`.
- Safe actions can run automatically.
- Unknown / sensitive actions are rejected.
- Separate random secrets for ChatGPT and the phone.
- The phone agent makes outbound HTTPS requests; no inbound port on your phone.
- Keep secrets private. Do not paste them into chats or publish them.

## 1. Create secrets
Generate two long random values on your phone or computer:
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Run it twice. Set:
- `BRIDGE_API_KEY`: used by ChatGPT Action
- `DEVICE_TOKEN`: used only by the Termux agent

## 2. Deploy the server
Deploy this folder as a Python web service on a trusted HTTPS host.
Build command:
```bash
pip install -r requirements.txt
```
Start command:
```bash
uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}
```
Set environment variables:
- `BRIDGE_API_KEY` = first secret
- `DEVICE_TOKEN` = second secret
- `DB_PATH` = `/var/data/bridge.db` if your host provides persistent storage; otherwise `bridge.db` (ephemeral storage may lose jobs).

Do not expose an HTTP-only endpoint to the public internet. Use the provider's HTTPS URL.

## 3. Configure the Custom GPT Action
In the GPT editor, add an Action and import `openapi.yaml`.
Set the server URL to your deployed HTTPS URL.
Configure API Key authentication using header name `X-Bridge-Key` and the `BRIDGE_API_KEY` secret.
The action exposes only named safe operations. The current ordinary ChatGPT chat does not automatically gain this Action; use the configured Custom GPT.

## 4. Set up Termux
Install the API package and Python if needed:
```bash
pkg update
pkg install python termux-api -y
mkdir -p ~/chatgpt-bridge
```
Copy `agent.py` to `~/chatgpt-bridge/agent.py`, then:
```bash
python -m pip install requests
export BRIDGE_URL="https://YOUR-SERVER-HOST"
export DEVICE_TOKEN="YOUR_DEVICE_TOKEN"
python ~/chatgpt-bridge/agent.py
```
Keep Termux running. Android battery optimization may stop background work. Do not enable unrestricted background operation unless you understand the battery/security trade-off.

## Supported initial actions
- `battery_status`: battery percentage/status
- `device_time`: local device date/time
- `storage_summary`: shared storage free/total summary (best effort)
- `notify_test`: sends a fixed test notification

The agent rejects all other action names. Extend the allowlist deliberately.

## Local approval / future Android app
This MVP does not yet include the Android companion APK or an approval UI. The next phase is an Android app that displays pairing status, pending approvals, command history, and connection health. For now, only the allowlisted read-only actions and fixed test notification can be queued.

## Important
This is a prototype. Before production use, add rate limiting, audit log retention, persistent secret management, device revocation, TLS enforcement at the host, and operational monitoring. Never add a general-purpose `run_shell` endpoint.
