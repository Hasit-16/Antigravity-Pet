"""Unit and integration tests for Antigravity Pet V2 features: PetLibrary, chimes, API, and custom sheets."""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.chimes import get_chime_wav  # noqa: E402
from antigravity_pet.config import PetConfig  # noqa: E402
from antigravity_pet.pets import PetLibrary  # noqa: E402
from antigravity_pet.server import PetHTTPServer  # noqa: E402
from antigravity_pet.sprites import SpriteSheet  # noqa: E402
from antigravity_pet.state_machine import PetStateMachine  # noqa: E402


def _make_png_data_url(width: int, height: int) -> str:
    img = Image.new("RGBA", (width, height), (120, 160, 220, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class V2FeaturesTests(unittest.TestCase):
    def test_chimes_produce_valid_wav_headers(self) -> None:
        for kind in ("review", "waiting", "task_failed"):
            wav = get_chime_wav(kind)
            self.assertIsNotNone(wav)
            assert wav is not None
            self.assertTrue(wav.startswith(b"RIFF"))
            self.assertIn(b"WAVE", wav[:16])

    def test_pet_library_crud_and_custom_profile_slicing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lib = PetLibrary(base_dir=Path(tmp))
            pets = lib.list_pets()
            self.assertEqual(pets[0].pet_id, "madanyu")
            self.assertFalse(lib.delete_pet("madanyu"))

            png_url = _make_png_data_url(256, 192)  # 4 cols x 3 rows of 64x64
            custom = lib.save_pet(
                name="Mini Bot",
                columns=4,
                rows=3,
                look_start_row=0,
                look_count=0,
                animations={"idle": {"row": 0, "durations_ms": [200, 200, 200, 200]}},
                png_data_url=png_url,
                svg_text="<svg xmlns='http://www.w3.org/2000/svg'/>",
            )
            self.assertEqual(custom.pet_id, "mini-bot")
            self.assertTrue(Path(custom.sprite_path).exists())
            self.assertTrue(custom.source_svg_path and Path(custom.source_svg_path).exists())

            sheet = SpriteSheet.load_profile(
                custom,
                target_width=96,
                target_height=96,
                timing_overrides={"idle": [100, 100, 100, 100]},
            )
            self.assertEqual(sheet.specs["idle"].frame_durations_ms, (100, 100, 100, 100))
            self.assertEqual(len(sheet.animations["idle"]), 4)
            # look_0 safely falls back to idle[0] when custom pet has 0 look poses
            self.assertEqual(sheet.get_frame("look_0", 0), sheet.animations["idle"][0])

            self.assertTrue(lib.delete_pet("mini-bot"))
            self.assertEqual(len(lib.list_pets()), 1)

    def test_state_machine_status_label_and_chime_edge(self) -> None:
        sm = PetStateMachine()
        self.assertEqual(sm.status_label(now=1.0), "Idle")
        self.assertIsNone(sm.consume_chime_event())

        sm.handle_hook_event(
            {"hookEventName": "PreToolUse", "conversationId": "c1", "toolCall": {"name": "run_command"}},
            now=2.0,
        )
        self.assertEqual(sm.status_label(now=2.1), "Working (run_command)")
        self.assertIsNone(sm.consume_chime_event())

        sm.handle_hook_event(
            {"hookEventName": "Stop", "conversationId": "c1", "terminationReason": "NO_TOOL_CALL", "error": ""},
            now=3.0,
        )
        self.assertEqual(sm.status_label(now=3.1), "Ready for review")
        self.assertEqual(sm.consume_chime_event(), "review")
        self.assertIsNone(sm.consume_chime_event())

    def test_pet_manager_http_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prev = os.environ.get("ANTIGRAVITY_PET_DIR")
            os.environ["ANTIGRAVITY_PET_DIR"] = tmp
            try:
                cfg = PetConfig()
                lib = PetLibrary(base_dir=Path(tmp))
                sm = PetStateMachine()
                reloads: list[str] = []
                server = PetHTTPServer(
                    state_machine=sm,
                    port=0,
                    on_command=reloads.append,
                    config=cfg,
                    pet_library=lib,
                )
                port = server.start()
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/ui", timeout=2) as r:
                        html = r.read().decode("utf-8")
                    self.assertIn("Antigravity Pet Manager", html)
                    self.assertIn("Eye Tracking", html)
                    self.assertIn("Snap near Corner", html)
                    self.assertIn('id="modeBasicBtn"', html)
                    self.assertIn('id="modeDevBtn"', html)
                    self.assertEqual(cfg.ui_mode, "basic")
                    self.assertIn('id="vSize" type="number"', html)
                    self.assertNotIn("Follow Antigravity Corner", html)
                    self.assertNotIn("2x Edge Smoothing", html)

                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/settings",
                        data=json.dumps({"frame_width": 160, "visibility_mode": "antigravity_only", "follow_ide": True, "ui_mode": "developer"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=2) as r:
                        res = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(res["ok"])
                    self.assertEqual(cfg.frame_width, 160)
                    self.assertEqual(cfg.visibility_mode, "antigravity_only")
                    self.assertTrue(cfg.follow_ide)
                    self.assertEqual(cfg.ui_mode, "developer")
                    self.assertIn("reload_config", reloads)

                    req_pet = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/pets",
                        data=json.dumps({"name": "Pixel Fox", "columns": 4, "rows": 2, "look_count": 0, "png_data_url": _make_png_data_url(128, 64)}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_pet, timeout=2) as r:
                        pet_res = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(pet_res["pet"]["pet_id"], "pixel-fox")
                    self.assertEqual(cfg.active_pet_id, "pixel-fox")
                finally:
                    server.stop()
            finally:
                if prev is None:
                    os.environ.pop("ANTIGRAVITY_PET_DIR", None)
                else:
                    os.environ["ANTIGRAVITY_PET_DIR"] = prev


if __name__ == "__main__":
    unittest.main()
