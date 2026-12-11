"""Windows startup (HKCU Run) registration helper for Antigravity Pet."""

from __future__ import annotations

import sys
from pathlib import Path

from .config import project_root

RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AntigravityPet"


def build_startup_command() -> str:
    """Return the quoted pythonw launcher command for Windows startup."""
    py = Path(sys.executable)
    if py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    launcher = project_root() / "launch_pet.pyw"
    return f'"{py}" "{launcher}"'


def is_autostart_enabled(subkey: str = RUN_SUBKEY, value_name: str = VALUE_NAME) -> bool:
    """Return True if AntigravityPet startup value exists in HKCU Run."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, value_name)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_autostart(enabled: bool, subkey: str = RUN_SUBKEY, value_name: str = VALUE_NAME) -> bool:
    """Enable or disable Windows startup registration for AntigravityPet."""
    if sys.platform != "win32":
        return False
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, build_startup_command())
        else:
            try:
                winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass
    return is_autostart_enabled(subkey=subkey, value_name=value_name)
