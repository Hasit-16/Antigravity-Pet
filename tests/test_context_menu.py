"""Unit tests for the custom dark rounded layered context menu."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.context_menu import (  # noqa: E402
    MenuEntry,
    compute_panel_geometry,
    hit_test_entry,
    place_menu_in_work_area,
    place_submenu_in_work_area,
    render_menu_panel_bgra,
)


class ContextMenuTests(unittest.TestCase):
    def _sample_entries(self) -> tuple[MenuEntry, ...]:
        sub = (
            MenuEntry(cmd_id=2000, label="Idle & Blink"),
            MenuEntry(cmd_id=2001, label="Working"),
        )
        return (
            MenuEntry(cmd_id=1000, label="Pet Manager..."),
            MenuEntry(is_divider=True),
            MenuEntry(label="Test animations", submenu=sub),
            MenuEntry(cmd_id=1004, label="Always on top", toggle=True),
            MenuEntry(cmd_id=1005, label="Quit", danger=True),
        )

    def test_geometry_hit_test_and_bgra_render(self) -> None:
        entries = self._sample_entries()
        geom = compute_panel_geometry(entries, header_title="Madanyu · Idle")
        self.assertGreaterEqual(geom.width, 236)
        self.assertEqual(len(geom.row_rects), 4)  # Divider is not clickable

        first_idx, x0, y0, x1, y1 = geom.row_rects[0]
        self.assertEqual(first_idx, 0)
        self.assertEqual(hit_test_entry(geom, (x0 + x1) // 2, (y0 + y1) // 2), 0)
        self.assertIsNone(hit_test_entry(geom, 0, 0))

        bgra = render_menu_panel_bgra(entries, geom, hovered_idx=2, header_title="Madanyu · Idle")
        self.assertEqual(len(bgra), geom.width * geom.height * 4)

    def test_work_area_clamping_and_submenu_flip(self) -> None:
        work = (0, 0, 1920, 1040)
        x, y = place_menu_in_work_area(1900, 1020, 250, 340, work)
        self.assertLessEqual(x + 250, 1920)
        self.assertLessEqual(y + 340, 1040)

        # Near right edge, submenu flips to the left of parent
        sx, sy = place_submenu_in_work_area(1700, 240, 500, 200, 260, work)
        self.assertLess(sx, 1700)
        self.assertGreaterEqual(sy, 0)


if __name__ == "__main__":
    unittest.main()
