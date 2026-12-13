"""Unit tests for Antigravity Pet sprite sheet slicing and premultiplied BGRA conversion."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.config import default_sprite_path  # noqa: E402
from antigravity_pet.sprites import (  # noqa: E402
    ANIMATION_SPECS,
    LOOK_DIRECTIONS,
    SpriteSheet,
    resolve_frame_index,
    rgba_to_premultiplied_bgra,
)


class SpriteSheetTests(unittest.TestCase):
    def test_premultiplied_bgra_conversion(self) -> None:
        # Pixel 1: fully transparent (RGB must zero out); Pixel 2: 50% alpha red; Pixel 3: opaque blue
        rgba = bytes([200, 100, 50, 0, 255, 0, 0, 128, 10, 20, 30, 255])
        bgra = rgba_to_premultiplied_bgra(rgba)
        self.assertEqual(bgra[0:4], bytes([0, 0, 0, 0]))
        self.assertEqual(bgra[4:8], bytes([0, 0, 128, 128]))
        self.assertEqual(bgra[8:12], bytes([30, 20, 10, 255]))

    def test_slice_pet_sheet_all_animations_and_16_looks(self) -> None:
        sprite_path = default_sprite_path()
        self.assertTrue(sprite_path.exists(), f"Missing sprite sheet at {sprite_path}")

        sheet = SpriteSheet.load(sprite_path, target_width=128, target_height=139)
        self.assertEqual(sheet.frame_width, 128)
        self.assertEqual(sheet.frame_height, 139)
        self.assertEqual(len(sheet.look_poses), LOOK_DIRECTIONS)

        for name, spec in ANIMATION_SPECS.items():
            frames = sheet.animations[name]
            self.assertEqual(len(frames), spec.frame_count)
            for idx, frame in enumerate(frames):
                self.assertEqual(len(frame.rgba), 128 * 139 * 4)
                self.assertEqual(len(frame.premultiplied_bgra), 128 * 139 * 4)
                img = Image.frombytes("RGBA", (128, 139), frame.rgba)
                self.assertIsNotNone(img.getbbox(), f"Empty frame in {name}[{idx}]")

        for sector, pose in enumerate(sheet.look_poses):
            img = Image.frombytes("RGBA", (128, 139), pose.rgba)
            self.assertIsNotNone(img.getbbox(), f"Empty look pose {sector}")

        self.assertEqual(len(sheet.look_blink_poses), LOOK_DIRECTIONS)
        for sector, blink_pose in enumerate(sheet.look_blink_poses):
            img = Image.frombytes("RGBA", (128, 139), blink_pose.rgba)
            self.assertIsNotNone(img.getbbox(), f"Empty look blink pose {sector}")
            self.assertEqual(len(blink_pose.premultiplied_bgra), 128 * 139 * 4)
        self.assertNotEqual(sheet.get_frame("look_0", 0).rgba, sheet.get_frame("look_blink_0", 0).rgba)

    def test_exact_frame_durations_and_last_frame_loop_delay(self) -> None:
        expected = {
            "idle": (840, 330, 330, 420, 420, 960),
            "run_right": (120, 120, 120, 120, 120, 120, 120, 220),
            "run_left": (120, 120, 120, 120, 120, 120, 120, 220),
            "wave": (140, 140, 140, 280),
            "jump": (140, 140, 140, 140, 280),
            "failed": (140, 140, 140, 140, 140, 140, 140, 240),
            "waiting": (150, 150, 150, 150, 150, 260),
            "working": (120, 120, 120, 120, 120, 220),
            "review": (150, 150, 150, 150, 150, 280),
        }
        for name, durations in expected.items():
            self.assertEqual(ANIMATION_SPECS[name].frame_durations_ms, durations)

        # Idle: 840 + 330 + 330 + 420 + 420 + 960 = 3300 ms
        idle = ANIMATION_SPECS["idle"]
        self.assertEqual(resolve_frame_index(idle, 0.000), 0)
        self.assertEqual(resolve_frame_index(idle, 0.839), 0)
        self.assertEqual(resolve_frame_index(idle, 0.840), 1)
        self.assertEqual(resolve_frame_index(idle, 1.170), 2)
        self.assertEqual(resolve_frame_index(idle, 1.500), 3)
        self.assertEqual(resolve_frame_index(idle, 1.920), 4)
        self.assertEqual(resolve_frame_index(idle, 2.340), 5)
        # Last frame held for full 960 ms (2340..3299 ms) before wrapping at 3300 ms
        self.assertEqual(resolve_frame_index(idle, 3.295), 5)
        self.assertEqual(resolve_frame_index(idle, 3.300), 0)
        self.assertEqual(resolve_frame_index(idle, 6.595), 5)
        self.assertEqual(resolve_frame_index(idle, 6.600), 0)


if __name__ == "__main__":
    unittest.main()
