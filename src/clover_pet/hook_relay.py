"""Stdlib-only Antigravity lifecycle hook relay for Clover Pet.

Reads Antigravity's hook JSON payload from stdin, forwards a minimal event to
Clover's local HTTP listener with a short timeout (failing open if Clover is
not running), and emits the valid no-op hook contract JSON on stdout.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_PORT = 47821
TIMEOUT_SECONDS = 0.15


def _resolve_port() -> int:
    env_port = os.environ.get("CLOVER_PORT")
    if env_port:
        try:
            return int(env_port)
        except ValueError:
            pass
    config_dir = os.environ.get("CLOVER_CONFIG_DIR")
    if config_dir:
        runtime_path = Path(config_dir) / "runtime.json"
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) / "CloverPet" if local_app_data else Path.home() / ".clover_pet"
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


def forward_event(payload: dict, port: int | None = None, timeout: float = TIMEOUT_SECONDS) -> bool:
    """Send normalized hook metadata to Clover's loopback listener; fail open on error."""
    target_port = _resolve_port() if port is None else port
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    compact = {
        "hookEventName": payload.get("hookEventName", ""),
        "conversationId": payload.get("conversationId", "default"),
        "toolCall": {"name": tool_call.get("name", "")},
        "error": payload.get("error", ""),
        "terminationReason": payload.get("terminationReason", ""),
        "fullyIdle": payload.get("fullyIdle", True),
    }
    body = json.dumps(compact).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{target_port}/event",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
        return True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    event_name = str(payload.get("hookEventName") or "")
    forward_event(payload)
    sys.stdout.write(json.dumps(build_stdout_response(event_name)))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
