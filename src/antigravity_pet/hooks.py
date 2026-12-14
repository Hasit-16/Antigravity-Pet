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
HOOK_SHIM_FILENAME = "antigravity_pet_hook.cmd"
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


def target_hooks_path(scope: str, workspace: Path | None = None) -> Path:
    """Return global or workspace hooks.json path."""
    if scope == "global":
        return Path.home() / ".gemini" / "config" / "hooks.json"
    if scope == "workspace":
        root = workspace or project_root()
        return root / ".agents" / "hooks.json"
    raise ValueError(f"Unsupported scope: {scope}")


def hook_shim_path(hooks_path: Path | None = None) -> Path:
    """Return the Windows `.cmd` shim path placed alongside `hooks.json`."""
    base = hooks_path or target_hooks_path("global")
    return base.parent / HOOK_SHIM_FILENAME


def build_windows_shim_content(
    python_exe: Path | None = None,
    relay_script: Path | None = None,
) -> str:
    """Build a fail-open `.cmd` wrapper so `hooks.json` avoids nested quotes."""
    py = resolve_pythonw(python_exe)
    relay = relay_script or (project_root() / "src" / "antigravity_pet" / "hook_relay.py")
    lines = [
        "@echo off",
        "setlocal",
        'set "EVENT_NAME=%~1"',
        f'set "PY_EXE={py}"',
        f'set "RELAY_PY={relay}"',
        'if exist "%PY_EXE%" if exist "%RELAY_PY%" (',
        '  "%PY_EXE%" "%RELAY_PY%" "%EVENT_NAME%"',
        "  if %errorlevel%==0 exit /b 0",
        ")",
        'if /I "%EVENT_NAME%"=="PreToolUse" (',
        '  echo {"decision":"allow"}',
        ') else if /I "%EVENT_NAME%"=="Stop" (',
        '  echo {"decision":"stop"}',
        ") else (",
        "  echo {}",
        ")",
        "exit /b 0",
        "",
    ]
    return "\r\n".join(lines)


def write_hook_shim(
    hooks_path: Path,
    python_exe: Path | None = None,
    relay_script: Path | None = None,
) -> Path:
    """Write the fail-open `.cmd` shim next to `hooks_path`."""
    shim = hook_shim_path(hooks_path)
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_bytes(build_windows_shim_content(python_exe=python_exe, relay_script=relay_script).encode("utf-8"))
    return shim


def build_hook_command(
    python_exe: Path | None = None,
    relay_script: Path | None = None,
    event_name: str = "",
    hooks_path: Path | None = None,
) -> str:
    """Build a fail-open hook command that never blocks Antigravity."""
    if os.name == "nt":
        shim = hook_shim_path(hooks_path)
        shim_str = f'"{shim}"' if " " in str(shim) else str(shim)
        return f"{shim_str} {event_name}".strip()
    py = resolve_pythonw(python_exe)
    relay = relay_script or (project_root() / "src" / "antigravity_pet" / "hook_relay.py")
    return f'"{py}" "{relay}" {event_name}'.strip()


def build_pet_hook_entry(
    python_exe: Path | None = None,
    relay_script: Path | None = None,
    hooks_path: Path | None = None,
) -> dict:
    """Build the `antigravity-pet` entry compatible with Antigravity's hooks.json schema."""
    entry: dict[str, object] = {"enabled": True}
    for event in HOOK_EVENTS_FLAT:
        cmd = build_hook_command(
            python_exe=python_exe,
            relay_script=relay_script,
            event_name=event,
            hooks_path=hooks_path,
        )
        entry[event] = [{"type": "command", "command": cmd, "timeout": 10}]
    for event in HOOK_EVENTS_MATCHED:
        cmd = build_hook_command(
            python_exe=python_exe,
            relay_script=relay_script,
            event_name=event,
            hooks_path=hooks_path,
        )
        entry[event] = [{"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 10}]}]
    return entry


def install_hooks(
    hooks_path: Path,
    entry: dict,
    python_exe: Path | None = None,
    relay_script: Path | None = None,
) -> Path:
    """Merge `antigravity-pet` into `hooks_path` and write the Windows `.cmd` shim."""
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        write_hook_shim(hooks_path, python_exe=python_exe, relay_script=relay_script)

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
    """Remove `antigravity-pet` and its `.cmd` shim, preserving other hooks."""
    shim = hook_shim_path(hooks_path)
    if shim.exists():
        try:
            shim.unlink()
        except OSError:
            pass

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


def _shim_needs_heal(shim_path: Path, expected_relay: Path) -> bool:
    if not shim_path.exists():
        return True
    try:
        text = shim_path.read_text(encoding="utf-8")
    except OSError:
        return True
    py_match = re.search(r'set "PY_EXE=([^"]+)"', text)
    relay_match = re.search(r'set "RELAY_PY=([^"]+)"', text)
    if not py_match or not relay_match:
        return True
    py_path = Path(py_match.group(1))
    relay_path = Path(relay_match.group(1))
    if not py_path.exists() or not relay_path.exists():
        return True
    try:
        if relay_path.resolve() != expected_relay.resolve():
            return True
    except OSError:
        return True
    return False


def _command_needs_heal(entry: object, expected_relay: Path, hooks_path: Path) -> bool:
    cmd = _extract_command(entry, "PreToolUse") or _extract_command(entry, "SessionStart")
    if not cmd:
        return True
    if os.name == "nt":
        if HOOK_SHIM_FILENAME not in cmd or "cmd /c" in cmd.lower():
            return True
        return _shim_needs_heal(hook_shim_path(hooks_path), expected_relay)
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
    """Auto-repair any registered Antigravity Pet hooks whose shim or paths are stale."""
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
            if has_legacy or _command_needs_heal(entry, expected_relay, path):
                install_hooks(path, build_pet_hook_entry(hooks_path=path))
                repaired.append(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return repaired
