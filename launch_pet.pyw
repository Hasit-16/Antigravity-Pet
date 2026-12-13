"""Windowless Windows launcher for Antigravity Pet."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _consume_launcher_flags(argv: list[str]) -> tuple[list[str], bool]:
    skip_update = os.environ.get("ANTIGRAVITY_PET_SKIP_UPDATE") == "1"
    remaining: list[str] = []
    for arg in argv:
        if arg == "--skip-update":
            skip_update = True
        elif arg.startswith("--delay="):
            try:
                delay = float(arg.split("=", 1)[1])
                if 0 < delay <= 5.0:
                    time.sleep(delay)
            except ValueError:
                pass
        else:
            remaining.append(arg)
    return remaining, skip_update


def _launch() -> int:
    remaining, skip_update = _consume_launcher_flags(sys.argv[1:])
    if not skip_update:
        try:
            from antigravity_pet.updater import pull_updates

            pull_updates(timeout_s=4.0)
        except Exception:
            pass

    from antigravity_pet.__main__ import main

    return main(remaining)


if __name__ == "__main__":
    raise SystemExit(_launch())
