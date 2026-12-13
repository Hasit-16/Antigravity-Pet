"""Unit tests for Windows setup helpers (icon generation and shortcut/hook paths)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from antigravity_pet.hooks import (  # noqa: E402
    HOOK_KEY,
    build_hook_command,
    heal_installed_hooks,
)
from setup_windows import generate_pet_ico, start_menu_shortcut_path  # noqa: E402


class SetupWindowsTests(unittest.TestCase):
    def test_generate_pet_ico_creates_valid_ico(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ico_path = generate_pet_ico(Path(tmp) / "pet.ico")
            self.assertTrue(ico_path.exists())
            data = ico_path.read_bytes()
            # Standard ICO header: reserved=0 (00 00), type=1 (01 00)
            self.assertEqual(data[:4], b"\x00\x00\x01\x00")
            self.assertGreater(len(data), 1024)

    def test_start_menu_shortcut_name_matches_windows_search_query(self) -> None:
        lnk = start_menu_shortcut_path()
        self.assertEqual(lnk.name, "Antigravity Pet.lnk")

    def test_hook_command_fails_open_when_paths_missing(self) -> None:
        pre_cmd = build_hook_command(
            python_exe=Path(r"C:\nonexistent_miniforge3\pythonw.exe"),
            relay_script=Path(r"C:\nonexistent_repo\hook_relay.py"),
            event_name="PreToolUse",
        )
        res_pre = subprocess.run(
            pre_cmd,
            shell=True,
            input='{"hook_event_name":"PreToolUse"}',
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(res_pre.returncode, 0)
        self.assertEqual(json.loads(res_pre.stdout.strip()), {"decision": "allow"})

        post_cmd = build_hook_command(
            python_exe=Path(r"C:\nonexistent_miniforge3\pythonw.exe"),
            relay_script=Path(r"C:\nonexistent_repo\hook_relay.py"),
            event_name="PostToolUse",
        )
        res_post = subprocess.run(
            post_cmd,
            shell=True,
            input='{"hook_event_name":"PostToolUse"}',
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(res_post.returncode, 0)
        self.assertEqual(json.loads(res_post.stdout.strip()), {})

    def test_heal_installed_hooks_repairs_stale_python_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hooks_file = Path(tmp) / "hooks.json"
            hooks_file.write_text(
                json.dumps(
                    {
                        HOOK_KEY: {
                            "enabled": True,
                            "SessionStart": [
                                {
                                    "type": "command",
                                    "command": '"C:\\Users\\friend\\miniforge3\\pythonw.exe" "C:\\old\\hook_relay.py"',
                                    "timeout": 10,
                                }
                            ],
                        },
                        "other-plugin": {"enabled": True},
                    }
                ),
                encoding="utf-8",
            )
            repaired = heal_installed_hooks([hooks_file])
            self.assertEqual(repaired, [hooks_file])
            updated = json.loads(hooks_file.read_text(encoding="utf-8"))
            self.assertIn("other-plugin", updated)
            cmd = updated[HOOK_KEY]["SessionStart"][0]["command"]
            self.assertIn("hook_relay.py", cmd)
            self.assertNotIn("miniforge3", cmd)


if __name__ == "__main__":
    unittest.main()
