"""Install or uninstall the pet's Antigravity lifecycle hooks safely."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HOOK_KEY = "antigravity-pet"
HOOK_EVENTS_FLAT = ("SessionStart", "PreInvocation", "PostInvocation", "Stop")
HOOK_EVENTS_MATCHED = ("PreToolUse", "PostToolUse")


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def build_pet_hook_entry(python_exe: Path | None = None, relay_script: Path | None = None) -> dict:
    """Build the `antigravity-pet` entry compatible with Antigravity's hooks.json schema."""
    py = python_exe or Path(sys.executable)
    # Prefer pythonw.exe on Windows so hook invocations never flash a console window.
    if py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    relay = relay_script or (project_root() / "src" / "antigravity_pet" / "hook_relay.py")
    cmd = f'"{py}" "{relay}"'
    handler = {"type": "command", "command": cmd, "timeout": 10}

    entry: dict[str, object] = {"enabled": True}
    for event in HOOK_EVENTS_FLAT:
        entry[event] = [dict(handler)]
    for event in HOOK_EVENTS_MATCHED:
        entry[event] = [{"matcher": "*", "hooks": [dict(handler)]}]
    return entry


def target_hooks_path(scope: str, workspace: Path | None = None) -> Path:
    if scope == "global":
        return Path.home() / ".gemini" / "config" / "hooks.json"
    if scope == "workspace":
        root = workspace or project_root()
        return root / ".agents" / "hooks.json"
    raise ValueError(f"Unsupported scope: {scope}")


def install_hooks(hooks_path: Path, entry: dict) -> Path:
    """Merge `antigravity-pet` into `hooks_path` without overwriting other existing hooks."""
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    if hooks_path.exists():
        raw = hooks_path.read_text(encoding="utf-8").strip()
        data = json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {hooks_path}")
    else:
        data = {}

    data[HOOK_KEY] = entry
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return hooks_path


def uninstall_hooks(hooks_path: Path) -> bool:
    """Remove `antigravity-pet` from `hooks_path`, preserving any other configured hooks."""
    if not hooks_path.exists():
        return False
    raw = hooks_path.read_text(encoding="utf-8").strip()
    data = json.loads(raw) if raw else {}
    if not isinstance(data, dict) or HOOK_KEY not in data:
        return False
    del data[HOOK_KEY]
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install/uninstall Antigravity Pet Antigravity hooks")
    parser.add_argument(
        "--scope",
        choices=("workspace", "global"),
        default="workspace",
        help="Where to install hooks.json (workspace=.agents/hooks.json, global=~/.gemini/config/hooks.json)",
    )
    parser.add_argument("--workspace", type=Path, help="Workspace root when --scope workspace")
    parser.add_argument("--uninstall", action="store_true", help="Remove antigravity-pet hook entry")
    args = parser.parse_args(argv)

    path = target_hooks_path(args.scope, workspace=args.workspace)
    if args.uninstall:
        removed = uninstall_hooks(path)
        print(f"{'Removed' if removed else 'Not present'}: {path}")
        return 0

    entry = build_pet_hook_entry()
    install_hooks(path, entry)
    print(f"Installed Antigravity Pet hooks in: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
