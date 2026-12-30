#!/usr/bin/env python3
"""Outbound-only phone agent for Freefall Phone Relay.

This process accepts only relay envelopes and forwards them to the fixed
localhost MCP gateway. It never executes shell commands or accepts arbitrary
hosts/ports from the relay.
"""
import base64
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CONFIG = Path.home() / ".config" / "freefall-phone-relay" / "relay.env"
GATEWAY_ENV = (
    Path.home()
    / "Freefall-WAN-Cloud-Engine"
    / "anti-render-server"
    / "apps"
    / "chatgpt-bridge"
    / "mcp-gateway"
    / ".env"
)
LOCAL_MCP_URL = "http://127.0.0.1:8766/mcp"
MAX_BODY = 2 * 1024 * 1024


def read_env(path: Path) -> dict[str, str]:
    values = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def post_json(url: str, payload: dict, headers: dict, timeout: int = 35):
    data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers={**headers, "Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def forward_to_local(task: dict, gateway_token: str) -> tuple[int, dict, bytes]:
    method = task.get("method")
    if method not in {"GET", "POST", "DELETE"}:
        return 405, {"content-type": "text/plain"}, b"Method not allowed"

    # The relay cannot choose a host or port. Only the fixed local MCP path is used.
    path = task.get("path", "")
    if not isinstance(path, str) or not path.startswith("/mcp") or path.startswith("//"):
        return 400, {"content-type": "text/plain"}, b"Invalid MCP path"

    try:
        body = base64.b64decode(task.get("body_b64", ""), validate=True)
    except Exception:
        return 400, {"content-type": "text/plain"}, b"Invalid request encoding"
    if len(body) > MAX_BODY:
        return 413, {"content-type": "text/plain"}, b"Request too large"

    headers = task.get("headers", {})
    if not isinstance(headers, dict):
        headers = {}
    safe = {
        key: value for key, value in headers.items()
        if key.lower() in {
            "content-type", "accept", "mcp-session-id",
            "mcp-protocol-version", "last-event-id"
        } and isinstance(value, str)
    }
    safe["Authorization"] = "Bearer " + gateway_token
    req = Request(
        "http://127.0.0.1:8766" + path,
        data=body if method == "POST" else None,
        headers=safe,
        method=method,
    )
    try:
        with urlopen(req, timeout=120) as response:
            response_body = response.read(MAX_BODY + 1)
            response_headers = {
                key.lower(): value for key, value in response.headers.items()
                if key.lower() in {
                    "content-type", "mcp-session-id", "mcp-protocol-version",
                    "cache-control", "retry-after"
                }
            }
            if len(response_body) > MAX_BODY:
                return 413, {"content-type": "text/plain"}, b"Gateway response too large"
            return response.status, response_headers, response_body
    except HTTPError as exc:
        response_body = exc.read(MAX_BODY + 1)
        response_headers = {
            key.lower(): value for key, value in exc.headers.items()
            if key.lower() in {
                "content-type", "mcp-session-id", "mcp-protocol-version",
                "cache-control", "retry-after"
            }
        }
        return exc.code, response_headers, response_body[:MAX_BODY]
    except (URLError, TimeoutError, OSError) as exc:
        return 502, {"content-type": "text/plain"}, ("Local MCP gateway error: " + str(exc)).encode("utf-8")[:1000]


def main():
    config = read_env(CONFIG)
    relay_url = config.get("RELAY_URL", "").rstrip("/")
    agent_token = config.get("PHONE_AGENT_TOKEN", "")
    gateway_token = read_env(GATEWAY_ENV).get("GATEWAY_TOKEN", "")

    if not relay_url.startswith("https://"):
        raise SystemExit("RELAY_URL must be an HTTPS URL in " + str(CONFIG))
    if len(agent_token) < 32:
        raise SystemExit("PHONE_AGENT_TOKEN must be at least 32 characters in " + str(CONFIG))
    if len(gateway_token) < 32:
        raise SystemExit("GATEWAY_TOKEN missing from the existing MCP gateway .env file")

    headers = {"X-Agent-Token": agent_token}
    print("Freefall Phone Relay agent started; local MCP target is fixed at 127.0.0.1:8766")
    print("Relay:", relay_url)

    while True:
        try:
            req = Request(relay_url + "/agent/poll", headers=headers, method="GET")
            with urlopen(req, timeout=35) as response:
                envelope = json.loads(response.read().decode("utf-8"))
            task = envelope.get("task")
            if not task:
                continue

            status, response_headers, response_body = forward_to_local(task, gateway_token)
            result = {
                "request_id": task["request_id"],
                "status_code": status,
                "headers": response_headers,
                "body_b64": base64.b64encode(response_body).decode("ascii"),
            }
            post_json(
                relay_url + "/agent/result",
                result,
                headers,
                timeout=35,
            )
        except KeyboardInterrupt:
            print("Freefall Phone Relay agent stopped.")
            return
        except Exception as exc:
            print("Relay connection/processing error:", str(exc)[:300])
            time.sleep(3)


if __name__ == "__main__":
    main()
