"""Configuration and path helpers for Antigravity Pet."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_PORT = 47821
DEFAULT_FRAME_WIDTH = 128
DEFAULT_FRAME_HEIGHT = 139  # Compact size preserving 192:208 cell aspect ratio


def project_root() -> Path:
    """Return the repository root directory."""
    return Path(__file__).resolve().parents[2]


def default_sprite_path() -> Path:
    """Return the default Madanyu sprite sheet path."""
    return project_root() / "assets" / "madanyu.png"


def config_dir() -> Path:
    """Return the local user data directory for Antigravity Pet."""
    override = os.environ.get("ANTIGRAVITY_PET_DIR")
    if override:
        return Path(override)
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AntigravityPet"
    return Path.home() / ".antigravity_pet"


def config_file_path() -> Path:
    """Return the persisted configuration file path."""
    return config_dir() / "config.json"


@dataclass
class PetConfig:
    """User-persisted settings for Antigravity Pet."""

    port: int = DEFAULT_PORT
    frame_width: int = DEFAULT_FRAME_WIDTH
    frame_height: int = DEFAULT_FRAME_HEIGHT
    always_on_top: bool = True
    hidden: bool = False
    x: int | None = None
    y: int | None = None
    close_enter_px: float | None = None
    close_exit_px: float | None = None
    far_enter_px: float | None = None
    far_exit_px: float | None = None
    sprite_path: str | None = None

    # V2 settings
    active_pet_id: str = "madanyu"
    visibility_mode: str = "always"  # "always" | "antigravity_only"
    follow_ide: bool = False
    double_click_action: str = "wave"  # "wave" | "jump" | "alternate"
    tooltip_enabled: bool = True
    sound_enabled: bool = True
    autostart: bool = False
    edge_smoothing: bool = True
    look_timeout_s: float = 20.0
    ui_mode: str = "basic"  # "basic" | "developer"
    timing_overrides: dict[str, list[int]] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "PetConfig":
        """Load config from disk, falling back to defaults on missing or invalid JSON."""
        path = config_file_path()
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid_fields = cls.__dataclass_fields__
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        return cls(**filtered)

    def save(self) -> None:
        """Persist configuration atomically to disk."""
        path = config_file_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)

    def resolved_sprite_path(self) -> Path:
        """Return the active sprite sheet path."""
        if self.sprite_path:
            candidate = Path(self.sprite_path)
            if candidate.exists():
                return candidate
        return default_sprite_path()

    def resolved_look_radii(self) -> tuple[float, float, float, float]:
        """Return (close_enter, close_exit, far_enter, far_exit) scaled to frame width."""
        ce = self.close_enter_px if self.close_enter_px is not None else round(self.frame_width * 0.33, 1)
        cx = self.close_exit_px if self.close_exit_px is not None else round(self.frame_width * 0.42, 1)
        fe = self.far_enter_px if self.far_enter_px is not None else round(self.frame_width * 2.5, 1)
        fx = self.far_exit_px if self.far_exit_px is not None else round(self.frame_width * 2.8, 1)
        return (ce, cx, fe, fx)
