"""Send synthetic Antigravity hook sequences to a running Antigravity Pet instance."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.hook_relay import _resolve_port, forward_event  # noqa: E402


def _send_preview(mode: str, port: int) -> None:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/preview",
        data=json.dumps({"mode": mode}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=1.0) as resp:
        resp.read()


def run_scenario(scenario: str, port: int, delay: float) -> None:
    conv = f"sim-{scenario}"
    if scenario == "normal":
        steps = [
            {"hookEventName": "SessionStart", "conversationId": conv},
            {"hookEventName": "PreInvocation", "conversationId": conv},
            {"hookEventName": "PreToolUse", "conversationId": conv, "toolCall": {"name": "read_file"}},
            {"hookEventName": "PostToolUse", "conversationId": conv, "toolCall": {"name": "read_file"}, "error": ""},
            {"hookEventName": "Stop", "conversationId": conv, "terminationReason": "NO_TOOL_CALL", "error": "", "fullyIdle": True},
        ]
    elif scenario == "waiting":
        steps = [
            {"hookEventName": "PreInvocation", "conversationId": conv},
            {"hookEventName": "PreToolUse", "conversationId": conv, "toolCall": {"name": "ask_question"}},
            {"hookEventName": "PostToolUse", "conversationId": conv, "toolCall": {"name": "ask_question"}, "error": ""},
            {"hookEventName": "Stop", "conversationId": conv, "terminationReason": "NO_TOOL_CALL", "error": "", "fullyIdle": True},
        ]
    elif scenario == "recoverable_error":
        steps = [
            {"hookEventName": "PreInvocation", "conversationId": conv},
            {"hookEventName": "PreToolUse", "conversationId": conv, "toolCall": {"name": "run_command"}},
            {"hookEventName": "PostToolUse", "conversationId": conv, "toolCall": {"name": "run_command"}, "error": "exit status 1"},
            {"hookEventName": "PreInvocation", "conversationId": conv},
            {"hookEventName": "PreToolUse", "conversationId": conv, "toolCall": {"name": "run_command"}},
            {"hookEventName": "PostToolUse", "conversationId": conv, "toolCall": {"name": "run_command"}, "error": ""},
            {"hookEventName": "Stop", "conversationId": conv, "terminationReason": "NO_TOOL_CALL", "error": "", "fullyIdle": True},
        ]
    elif scenario == "task_failed":
        steps = [
            {"hookEventName": "PreInvocation", "conversationId": conv},
            {"hookEventName": "Stop", "conversationId": conv, "terminationReason": "ERROR", "error": "Model API failure", "fullyIdle": True},
        ]
    else:
        raise ValueError(f"Unknown scenario: {scenario}")

    for idx, event in enumerate(steps):
        ok = forward_event(event, port=port, timeout=1.0)
        print(f"[{idx + 1}/{len(steps)}] {event['hookEventName']} -> {'ok' if ok else 'unreachable'}")
        if idx + 1 < len(steps):
            time.sleep(delay)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate Antigravity events for Antigravity Pet")
    parser.add_argument(
        "scenario",
        choices=("normal", "waiting", "recoverable_error", "task_failed", "wave", "jump", "look_sweep", "auto"),
        help="Scenario or manual animation preview to trigger",
    )
    parser.add_argument("--port", type=int, help="Target Antigravity Pet HTTP port")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between steps in scenarios")
    args = parser.parse_args(argv)

    port = args.port or _resolve_port()
    if args.scenario in ("wave", "jump", "look_sweep", "auto"):
        _send_preview(args.scenario, port)
        print(f"Triggered preview: {args.scenario}")
        return 0

    run_scenario(args.scenario, port=port, delay=args.delay)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
