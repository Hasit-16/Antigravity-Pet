"""Entry point for running Clover Pet."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import CloverConfig
from .pets import PetLibrary
from .server import CloverHTTPServer
from .sprites import SpriteSheet
from .state_machine import CloverStateMachine
from .window_win32 import CloverOverlayWindow


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clover — Google Antigravity desktop pet")
    parser.add_argument("--sprite", type=Path, help="Path to 8x11 RGBA Clover sprite sheet PNG")
    parser.add_argument("--port", type=int, help="Loopback HTTP port for hook events (default: 47821)")
    parser.add_argument("--size", type=int, help="Target sprite width in pixels (height scales proportionally)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = CloverConfig.load()
    pet_library = PetLibrary()

    if args.port is not None:
        config.port = args.port
    if args.size is not None and args.size >= 48:
        config.frame_width = args.size
        config.frame_height = round(args.size * 208 / 192)

    profile = pet_library.get_pet(config.active_pet_id)
    if args.sprite is not None:
        sprites = SpriteSheet.load(
            args.sprite,
            target_width=config.frame_width,
            target_height=config.frame_height,
            edge_smoothing=config.edge_smoothing,
        )
    else:
        config.frame_height = round(config.frame_width * profile.cell_aspect)
        sprites = SpriteSheet.load_profile(
            profile,
            target_width=config.frame_width,
            target_height=config.frame_height,
            edge_smoothing=config.edge_smoothing,
            timing_overrides=config.timing_overrides,
        )

    close_enter, close_exit, far_enter, far_exit = config.resolved_look_radii()
    state_machine = CloverStateMachine(
        close_enter_px=close_enter,
        close_exit_px=close_exit,
        far_enter_px=far_enter,
        far_exit_px=far_exit,
        look_timeout_s=config.look_timeout_s,
    )
    state_machine.set_animation_specs(sprites.specs)

    window = CloverOverlayWindow(
        sprites=sprites,
        state_machine=state_machine,
        config=config,
        pet_library=pet_library,
    )
    server = CloverHTTPServer(
        state_machine=state_machine,
        port=config.port,
        on_command=window.post_remote_command,
        config=config,
        pet_library=pet_library,
    )

    actual_port = server.start()
    config.port = actual_port
    try:
        window.create()
        window.run_loop()
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
