"""Install or uninstall Antigravity Pet's Antigravity lifecycle hooks safely."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from antigravity_pet.hooks import (  # noqa: E402
    HOOK_KEY,
    build_pet_hook_entry,
    install_hooks,
    target_hooks_path,
    uninstall_hooks,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install/uninstall Antigravity Pet Antigravity hooks")
    parser.add_argument(
        "--scope",
        choices=("workspace", "global"),
        default="workspace",
        help="Where to install hooks.json (workspace=.agents/hooks.json, global=~/.gemini/config/hooks.json)",
    )
    parser.add_argument("--workspace", type=Path, help="Workspace root when --scope workspace")
    parser.add_argument("--uninstall", action="store_true", help=f"Remove {HOOK_KEY} hook entry")
    args = parser.parse_args(argv)

    path = target_hooks_path(args.scope, workspace=args.workspace)
    if args.uninstall:
        removed = uninstall_hooks(path)
        print(f"{'Removed' if removed else 'Not present'}: {path}")
        return 0

    entry = build_pet_hook_entry(hooks_path=path)
    install_hooks(path, entry)
    print(f"Installed Antigravity Pet hooks in: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
