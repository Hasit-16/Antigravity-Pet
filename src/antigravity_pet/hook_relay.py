"""Stdlib-only Antigravity lifecycle hook relay for Antigravity Pet.

Reads Antigravity's hook JSON payload from stdin, forwards a minimal event to
the pet's local HTTP listener over a direct loopback socket with a short timeout
(failing open if Antigravity Pet is not running), and emits the valid no-op hook JSON.
"""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

DEFAULT_PORT = 47821
TIMEOUT_SECONDS = 0.12


def _resolve_port() -> int:
    env_port = os.environ.get("ANTIGRAVITY_PET_PORT")
    if env_port:
        try:
            return int(env_port)
        except ValueError:
            pass
    config_dir = os.environ.get("ANTIGRAVITY_PET_DIR")
    if config_dir:
        runtime_path = Path(config_dir) / "runtime.json"
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) / "AntigravityPet" if local_app_data else Path.home() / ".antigravity_pet"
        runtime_path = base / "runtime.json"
    try:
        data = json.loads(runtime_path.read_text(encoding="utf-8"))
        return int(data["port"])
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return DEFAULT_PORT


def build_stdout_response(event_name: str) -> dict[str, str]:
    """Return the required no-op stdout JSON object for each Antigravity hook event."""
    if event_name == "PreToolUse":
        return {"decision": "allow"}
    if event_name == "Stop":
        return {"decision": "stop"}
    return {}


def forward_event(
    payload: dict,
    port: int | None = None,
    timeout: float = TIMEOUT_SECONDS,
    event_name: str = "",
) -> bool:
    """Send normalized hook metadata to the pet's loopback listener; fail open on error."""
    target_port = _resolve_port() if port is None else port
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    resolved_event = str(
        payload.get("hookEventName") or payload.get("hook_event_name") or event_name or ""
    )
    compact = {
        "hookEventName": resolved_event,
        "conversationId": payload.get("conversationId", "default"),
        "toolCall": {"name": tool_call.get("name", "")},
        "error": payload.get("error", ""),
        "terminationReason": payload.get("terminationReason", ""),
        "fullyIdle": payload.get("fullyIdle", True),
    }
    body = json.dumps(compact, separators=(",", ":")).encode("utf-8")
    req = (
        f"POST /event HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{target_port}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Connection: close\r\n\r\n"
    ).encode("ascii") + body
    try:
        with socket.create_connection(("127.0.0.1", target_port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(req)
            sock.recv(256)
        return True
    except OSError:
        return False


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    cli_event = sys.argv[1] if len(sys.argv) > 1 else ""
    event_name = str(
        payload.get("hookEventName") or payload.get("hook_event_name") or cli_event or ""
    )
    forward_event(payload, event_name=event_name)
    sys.stdout.write(json.dumps(build_stdout_response(event_name)))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
