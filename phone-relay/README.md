# Freefall Phone Relay

A small HTTPS relay that lets ChatGPT reach the existing MCP gateway on a phone behind mobile carrier NAT. The phone initiates all network connections; no inbound port is opened on the phone.

## Architecture

ChatGPT -> Render HTTPS /mcp -> relay queue -> outbound phone poll -> fixed localhost MCP gateway (127.0.0.1:8766).

The relay does not render media, access project files, or execute shell commands. It forwards only MCP POST and DELETE requests to the fixed local MCP endpoint.

## Render deployment

- Runtime: Python
- Root directory: phone-relay
- Build command: pip install -r requirements.txt
- Start command: uvicorn relay_server:app --host 0.0.0.0 --port $PORT
- Health check: /healthz
- Plan: free for initial testing only

Set two environment variables in Render:
- MCP_PATH_SECRET: random secret, at least 48 characters. It becomes the final segment of the public MCP URL.
- PHONE_AGENT_TOKEN: a different random secret, at least 32 characters.

Do not put secrets in Git.

## Phone setup

The phone agent uses Python's standard library and the existing gateway token file:
~/Freefall-WAN-Cloud-Engine/anti-render-server/apps/chatgpt-bridge/mcp-gateway/.env

Create:
~/.config/freefall-phone-relay/relay.env

with:
RELAY_URL=https://YOUR-RENDER-SERVICE.onrender.com
PHONE_AGENT_TOKEN=YOUR_PHONE_AGENT_TOKEN

Protect this file (chmod 600). The agent forwards only to http://127.0.0.1:8766/mcp and reads GATEWAY_TOKEN from the existing gateway .env. It never accepts an arbitrary host, port, path, or shell command.

## MCP client

Configure the remote MCP URL as:
https://YOUR-RENDER-SERVICE.onrender.com/mcp/YOUR_MCP_PATH_SECRET

In ChatGPT, select **No authentication**. The unguessable path secret protects this personal endpoint over HTTPS; keep the complete URL private and rotate the secret if it is exposed.

## Operational limits

This first version keeps its request queue in memory and supports one phone agent. A Render restart drops in-flight requests. The free service may spin down if phone polling stops, so keep the phone agent running and test after deployment. For reliable always-on use, choose an always-on paid plan only after reviewing its price.

## Endpoints

- GET /healthz — service health and phone connection status (no secrets)
- GET /agent/poll — authenticated phone-agent long poll
- POST /agent/result — authenticated phone-agent result
- POST /mcp/{path_secret} — secret-path MCP proxy
- DELETE /mcp/{path_secret} — secret-path MCP session termination proxy

There is no arbitrary shell or general HTTP proxy endpoint.
