"""Unit and integration tests for the pet's hook relay and loopback HTTP server."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.hook_relay import build_stdout_response  # noqa: E402
from antigravity_pet.server import PetHTTPServer  # noqa: E402
from antigravity_pet.state_machine import PetStateMachine  # noqa: E402


class HookRelayTests(unittest.TestCase):
    def test_stdout_contracts(self) -> None:
        self.assertEqual(build_stdout_response("PreToolUse"), {"decision": "allow"})
        self.assertEqual(build_stdout_response("Stop"), {"decision": "stop"})
        self.assertEqual(build_stdout_response("PreInvocation"), {})
        self.assertEqual(build_stdout_response("PostToolUse"), {})

    def test_relay_fails_open_when_pet_is_not_running(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["ANTIGRAVITY_PET_DIR"] = tmp
            env["ANTIGRAVITY_PET_PORT"] = "59997"
            proc = subprocess.run(
                [sys.executable, "-m", "antigravity_pet.hook_relay"],
                input=json.dumps({"hookEventName": "PreToolUse", "conversationId": "c1"}),
                text=True,
                capture_output=True,
                env=env,
                cwd=str(Path(__file__).resolve().parents[1] / "src"),
                timeout=3,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), {"decision": "allow"})

    def test_relay_cli_event_fallback_when_stdin_omits_event_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["ANTIGRAVITY_PET_DIR"] = tmp
            env["ANTIGRAVITY_PET_PORT"] = "59997"
            proc = subprocess.run(
                [sys.executable, "-m", "antigravity_pet.hook_relay", "PreToolUse"],
                input=json.dumps({"conversationId": "c1"}),
                text=True,
                capture_output=True,
                env=env,
                cwd=str(Path(__file__).resolve().parents[1] / "src"),
                timeout=3,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), {"decision": "allow"})

    def test_relay_delivers_events_to_live_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prev = os.environ.get("ANTIGRAVITY_PET_DIR")
            os.environ["ANTIGRAVITY_PET_DIR"] = tmp
            sm = PetStateMachine()
            server = PetHTTPServer(state_machine=sm, port=0)
            actual_port = server.start()
            try:
                env = os.environ.copy()
                env["ANTIGRAVITY_PET_DIR"] = tmp
                env.pop("ANTIGRAVITY_PET_PORT", None)

                proc1 = subprocess.run(
                    [sys.executable, "-m", "antigravity_pet.hook_relay"],
                    input=json.dumps(
                        {
                            "hookEventName": "PreToolUse",
                            "conversationId": "c-live",
                            "toolCall": {"name": "ask_question"},
                        }
                    ),
                    text=True,
                    capture_output=True,
                    env=env,
                    cwd=str(Path(__file__).resolve().parents[1] / "src"),
                    timeout=3,
                    check=False,
                )
                self.assertEqual(proc1.returncode, 0)
                self.assertEqual(json.loads(proc1.stdout), {"decision": "allow"})
                self.assertEqual(sm.current_status()["aggregatedState"], "waiting")

                proc2 = subprocess.run(
                    [sys.executable, "-m", "antigravity_pet.hook_relay"],
                    input=json.dumps(
                        {
                            "hookEventName": "Stop",
                            "conversationId": "c-live",
                            "terminationReason": "NO_TOOL_CALL",
                            "error": "",
                            "fullyIdle": True,
                        }
                    ),
                    text=True,
                    capture_output=True,
                    env=env,
                    cwd=str(Path(__file__).resolve().parents[1] / "src"),
                    timeout=3,
                    check=False,
                )
                self.assertEqual(proc2.returncode, 0)
                self.assertEqual(json.loads(proc2.stdout), {"decision": "stop"})
                self.assertEqual(sm.current_status()["aggregatedState"], "review")
                self.assertGreater(actual_port, 0)
            finally:
                server.stop()
                if prev is None:
                    os.environ.pop("ANTIGRAVITY_PET_DIR", None)
                else:
                    os.environ["ANTIGRAVITY_PET_DIR"] = prev


if __name__ == "__main__":
    unittest.main()
