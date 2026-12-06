"""Entry point for running Clover Pet."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import CloverConfig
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

    if args.port is not None:
        config.port = args.port
    if args.size is not None and args.size >= 48:
        config.frame_width = args.size
        config.frame_height = round(args.size * 208 / 192)

    sprite_path = args.sprite if args.sprite is not None else config.resolved_sprite_path()
    sprites = SpriteSheet.load(
        sprite_path,
        target_width=config.frame_width,
        target_height=config.frame_height,
    )

    close_enter = config.close_enter_px if config.close_enter_px is not None else round(config.frame_width * 0.33, 1)
    close_exit = config.close_exit_px if config.close_exit_px is not None else round(config.frame_width * 0.42, 1)
    far_enter = config.far_enter_px if config.far_enter_px is not None else round(config.frame_width * 2.5, 1)
    far_exit = config.far_exit_px if config.far_exit_px is not None else round(config.frame_width * 2.8, 1)
    state_machine = CloverStateMachine(
        close_enter_px=close_enter,
        close_exit_px=close_exit,
        far_enter_px=far_enter,
        far_exit_px=far_exit,
    )

    window = CloverOverlayWindow(sprites=sprites, state_machine=state_machine, config=config)
    server = CloverHTTPServer(
        state_machine=state_machine,
        port=config.port,
        on_command=window.post_remote_command,
    )

    server.start()
    try:
        window.create()
        window.run_loop()
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
