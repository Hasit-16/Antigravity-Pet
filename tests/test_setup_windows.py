"""Unit tests for Windows setup helpers (icon generation and shortcut/hook paths)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from setup_windows import generate_clover_ico, start_menu_shortcut_path  # noqa: E402


class SetupWindowsTests(unittest.TestCase):
    def test_generate_clover_ico_creates_valid_ico(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ico_path = generate_clover_ico(Path(tmp) / "clover.ico")
            self.assertTrue(ico_path.exists())
            data = ico_path.read_bytes()
            # Standard ICO header: reserved=0 (00 00), type=1 (01 00)
            self.assertEqual(data[:4], b"\x00\x00\x01\x00")
            self.assertGreater(len(data), 1024)

    def test_start_menu_shortcut_name_matches_windows_search_query(self) -> None:
        lnk = start_menu_shortcut_path()
        self.assertEqual(lnk.name, "Antigravity Pet.lnk")


if __name__ == "__main__":
    unittest.main()
