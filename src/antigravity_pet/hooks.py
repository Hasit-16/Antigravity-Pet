"""Antigravity lifecycle hook builder, installer, and startup auto-healer."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from .config import project_root

HOOK_KEY = "antigravity-pet"
LEGACY_HOOK_KEY = "clover-pet"
HOOK_EVENTS_FLAT = ("SessionStart", "PreInvocation", "PostInvocation", "Stop")
HOOK_EVENTS_MATCHED = ("PreToolUse", "PostToolUse")


def resolve_pythonw(python_exe: Path | None = None) -> Path:
    """Return a valid pythonw.exe (preferred on Windows) or python executable."""
    py = python_exe or Path(sys.executable)
    if os.name == "nt" and py.name.lower() == "python.exe":
        pyw = py.parent / "pythonw.exe"
        if pyw.exists():
            py = pyw
    if py.exists():
        return py
    for candidate in ("pythonw", "python"):
        found = shutil.which(candidate)
        if found:
            return Path(found)
    return py


def build_hook_command(
    python_exe: Path | None = None,
    relay_script: Path | None = None,
    event_name: str = "",
) -> str:
    """Build a fail-open hook command that never blocks Antigravity if files move/vanish."""
    py = resolve_pythonw(python_exe)
    relay = relay_script or (project_root() / "src" / "antigravity_pet" / "hook_relay.py")
    if os.name == "nt":
        if event_name == "PreToolUse":
            fallback = '{"decision":"allow"}'
        elif event_name == "Stop":
            fallback = '{"decision":"stop"}'
        else:
            fallback = "{}"
        # Guard with `if exist` so uninstalling Python or deleting the repo still allows Antigravity to run.
        return f'cmd /c if exist "{py}" (if exist "{relay}" ("{py}" "{relay}") else (echo {fallback})) else (echo {fallback})'
    return f'"{py}" "{relay}"'


def build_pet_hook_entry(python_exe: Path | None = None, relay_script: Path | None = None) -> dict:
    """Build the `antigravity-pet` entry compatible with Antigravity's hooks.json schema."""
    entry: dict[str, object] = {"enabled": True}
    for event in HOOK_EVENTS_FLAT:
        cmd = build_hook_command(python_exe=python_exe, relay_script=relay_script, event_name=event)
        entry[event] = [{"type": "command", "command": cmd, "timeout": 10}]
    for event in HOOK_EVENTS_MATCHED:
        cmd = build_hook_command(python_exe=python_exe, relay_script=relay_script, event_name=event)
        entry[event] = [{"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 10}]}]
    return entry


def target_hooks_path(scope: str, workspace: Path | None = None) -> Path:
    """Return global or workspace hooks.json path."""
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

    data.pop(LEGACY_HOOK_KEY, None)
    data[HOOK_KEY] = entry
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return hooks_path


def uninstall_hooks(hooks_path: Path) -> bool:
    """Remove `antigravity-pet` (and any legacy key) from `hooks_path`, preserving other hooks."""
    if not hooks_path.exists():
        return False
    raw = hooks_path.read_text(encoding="utf-8").strip()
    data = json.loads(raw) if raw else {}
    if not isinstance(data, dict):
        return False
    removed = False
    for key in (HOOK_KEY, LEGACY_HOOK_KEY):
        if key in data:
            del data[key]
            removed = True
    if removed:
        hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return removed


def _extract_command(entry: object, event: str) -> str:
    if not isinstance(entry, dict):
        return ""
    items = entry.get(event)
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        return ""
    if event in HOOK_EVENTS_MATCHED:
        hooks = items[0].get("hooks")
        if isinstance(hooks, list) and hooks and isinstance(hooks[0], dict):
            return str(hooks[0].get("command", ""))
        return ""
    return str(items[0].get("command", ""))


def _command_needs_heal(entry: object, expected_relay: Path) -> bool:
    cmd = _extract_command(entry, "SessionStart")
    if not cmd:
        return True
    if os.name == "nt":
        if not cmd.lstrip().lower().startswith("cmd /c if exist "):
            return True
        pre_tool_cmd = _extract_command(entry, "PreToolUse")
        if '"decision":"allow"' not in pre_tool_cmd:
            return True
    quoted = re.findall(r'"([^"]+)"', cmd)
    if len(quoted) < 2:
        return True
    py_path = Path(quoted[0])
    relay_path = Path(quoted[1])
    if not py_path.exists() or not relay_path.exists():
        return True
    try:
        if relay_path.resolve() != expected_relay.resolve():
            return True
    except OSError:
        return True
    return False


def heal_installed_hooks(hooks_paths: list[Path] | None = None) -> list[Path]:
    """Auto-repair any registered Antigravity Pet hooks whose Python or relay path is stale."""
    candidates = hooks_paths or [
        target_hooks_path("global"),
        target_hooks_path("workspace"),
    ]
    expected_relay = project_root() / "src" / "antigravity_pet" / "hook_relay.py"
    repaired: list[Path] = []
    for path in candidates:
        if not path.exists():
            continue
        try:
            raw = path.read_text(encoding="utf-8").strip()
            data = json.loads(raw) if raw else {}
            if not isinstance(data, dict):
                continue
            has_legacy = LEGACY_HOOK_KEY in data
            entry = data.get(HOOK_KEY) or data.get(LEGACY_HOOK_KEY)
            if entry is None:
                continue
            if has_legacy or _command_needs_heal(entry, expected_relay):
                install_hooks(path, build_pet_hook_entry())
                repaired.append(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return repaired
