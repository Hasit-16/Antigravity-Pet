"""Windows setup helper: generates Antigravity Pet .ico, Start Menu shortcut, and Antigravity hooks."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from install_hooks import build_pet_hook_entry, install_hooks, target_hooks_path, uninstall_hooks  # noqa: E402


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def pet_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AntigravityPet"
    return Path.home() / ".antigravity_pet"


def start_menu_shortcut_path() -> Path:
    app_data = os.environ.get("APPDATA")
    base = Path(app_data) if app_data else (Path.home() / "AppData" / "Roaming")
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Antigravity Pet.lnk"


def generate_pet_ico(output_path: Path, sprite_path: Path | None = None) -> Path:
    """Slice the pet's idle frame 0 and save a multi-resolution Windows .ico file."""
    src = sprite_path or (project_root() / "assets" / "madanyu.png")
    with Image.open(src) as img:
        rgba = img.convert("RGBA")
    w, h = rgba.size
    cell = rgba.crop((0, 0, round(w / 8), round(h / 11)))
    side = max(cell.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.alpha_composite(cell, ((side - cell.width) // 2, (side - cell.height) // 2))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    square.save(
        output_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return output_path


def _resolve_pythonw() -> Path:
    py = Path(sys.executable)
    if py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        return py.parent / "pythonw.exe"
    return py


def create_start_menu_shortcut(ico_path: Path, shortcut_path: Path | None = None) -> Path:
    """Create the Start Menu .lnk shortcut so Windows Search indexes 'Antigravity Pet'."""
    lnk = shortcut_path or start_menu_shortcut_path()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    root = project_root()
    pyw = _resolve_pythonw()
    launcher = root / "launch_pet.pyw"

    def _ps_escape(val: Path | str) -> str:
        return str(val).replace("'", "''")

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{_ps_escape(lnk)}'); "
        f"$sc.TargetPath = '{_ps_escape(pyw)}'; "
        f"$sc.Arguments = '\"{_ps_escape(launcher)}\"'; "
        f"$sc.WorkingDirectory = '{_ps_escape(root)}'; "
        f"$sc.IconLocation = '{_ps_escape(ico_path)},0'; "
        "$sc.Description = 'Antigravity Pet — Desktop Companion'; "
        "$sc.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
        capture_output=True,
        text=True,
    )
    return lnk


def install_all(scope: str = "global") -> tuple[Path, Path, Path]:
    """Generate icon, create Start Menu shortcut, and register Antigravity hooks."""
    ico = generate_pet_ico(pet_data_dir() / "pet.ico")
    lnk = create_start_menu_shortcut(ico)
    hooks_path = target_hooks_path(scope)
    install_hooks(hooks_path, build_pet_hook_entry(hooks_path=hooks_path))
    return ico, lnk, hooks_path


def uninstall_all(scope: str = "global") -> tuple[bool, bool]:
    """Remove Start Menu shortcut and Antigravity hook entry."""
    lnk = start_menu_shortcut_path()
    lnk_removed = False
    if lnk.exists():
        lnk.unlink()
        lnk_removed = True
    hooks_removed = uninstall_hooks(target_hooks_path(scope))
    return lnk_removed, hooks_removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set up Antigravity Pet on Windows")
    parser.add_argument("--scope", choices=("global", "workspace"), default="global")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args(argv)

    if args.uninstall:
        lnk_removed, hooks_removed = uninstall_all(scope=args.scope)
        print(f"Start Menu shortcut removed: {lnk_removed}")
        print(f"Antigravity hooks removed: {hooks_removed}")
        return 0

    ico, lnk, hooks_path = install_all(scope=args.scope)
    print(f"Icon created: {ico}")
    print(f"Start Menu shortcut created: {lnk}")
    print(f"Antigravity hooks configured: {hooks_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
