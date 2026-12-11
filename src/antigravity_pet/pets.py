"""Multi-pet library storage for Antigravity Pet V2 Pet Manager."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import config_dir, default_sprite_path

DEFAULT_PET_ID = "madanyu"

DEFAULT_PET_ANIMATIONS: dict[str, dict] = {
    "idle": {"row": 0, "durations_ms": [280, 110, 110, 140, 140, 320], "loop": True},
    "run_right": {"row": 1, "durations_ms": [120, 120, 120, 120, 120, 120, 120, 220], "loop": True},
    "run_left": {"row": 2, "durations_ms": [120, 120, 120, 120, 120, 120, 120, 220], "loop": True},
    "wave": {"row": 3, "durations_ms": [140, 140, 140, 280], "loop": False},
    "jump": {"row": 4, "durations_ms": [140, 140, 140, 140, 280], "loop": False},
    "failed": {"row": 5, "durations_ms": [140, 140, 140, 140, 140, 140, 140, 240], "loop": True},
    "waiting": {"row": 6, "durations_ms": [150, 150, 150, 150, 150, 260], "loop": True},
    "working": {"row": 7, "durations_ms": [120, 120, 120, 120, 120, 220], "loop": True},
    "review": {"row": 8, "durations_ms": [150, 150, 150, 150, 150, 280], "loop": True},
}
DEFAULT_PET_ANIMATIONS = DEFAULT_PET_ANIMATIONS


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "custom-pet"


def _decode_data_url(data_url: str) -> bytes:
    if "," in data_url and data_url.lstrip().startswith("data:"):
        _, b64 = data_url.split(",", 1)
        return base64.b64decode(b64)
    return base64.b64decode(data_url)


@dataclass
class PetProfile:
    """Metadata and sprite layout for a saved desktop pet."""

    pet_id: str
    name: str
    sprite_path: str
    columns: int = 8
    rows: int = 11
    cell_aspect: float = 208.0 / 192.0
    look_start_row: int = 9
    look_count: int = 16
    animations: dict[str, dict] = field(default_factory=lambda: json.loads(json.dumps(DEFAULT_PET_ANIMATIONS)))
    builtin: bool = False
    source_svg_path: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "PetProfile":
        valid = cls.__dataclass_fields__
        filtered = {k: v for k, v in data.items() if k in valid}
        return cls(**filtered)


class PetLibrary:
    """Manages built-in Madanyu and user-added custom pets under `%LOCALAPPDATA%/AntigravityPet/pets`."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.pets_dir = (base_dir or config_dir()) / "pets"
        self.library_file = self.pets_dir / "library.json"

    def _builtin_madanyu(self) -> PetProfile:
        custom_override = self.pets_dir / DEFAULT_PET_ID / "sprite.png"
        sprite = str(custom_override if custom_override.exists() else default_sprite_path())
        return PetProfile(
            pet_id=DEFAULT_PET_ID,
            name="Madanyu",
            sprite_path=sprite,
            columns=8,
            rows=11,
            cell_aspect=208.0 / 192.0,
            look_start_row=9,
            look_count=16,
            animations=json.loads(json.dumps(DEFAULT_PET_ANIMATIONS)),
            builtin=True,
        )

    def _load_custom_map(self) -> dict[str, dict]:
        if not self.library_file.exists():
            return {}
        try:
            data = json.loads(self.library_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save_custom_map(self, data: dict[str, dict]) -> None:
        self.pets_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.library_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.library_file)

    def list_pets(self) -> list[PetProfile]:
        """Return all pets with built-in Madanyu first."""
        custom = self._load_custom_map()
        pets: list[PetProfile] = []
        if DEFAULT_PET_ID in custom:
            default_data = dict(custom[DEFAULT_PET_ID])
            default_data["builtin"] = True
            if not Path(str(default_data.get("sprite_path", ""))).exists():
                default_data["sprite_path"] = str(default_sprite_path())
            pets.append(PetProfile.from_dict(default_data))
        else:
            pets.append(self._builtin_madanyu())

        for pid, raw in custom.items():
            if pid in (DEFAULT_PET_ID, "pet"):
                continue
            if isinstance(raw, dict):
                pets.append(PetProfile.from_dict(raw))
        return pets

    def get_pet(self, pet_id: str) -> PetProfile:
        """Return the requested pet profile, falling back to Madanyu if missing."""
        for pet in self.list_pets():
            if pet.pet_id == pet_id:
                return pet
        return self._builtin_madanyu()

    def save_pet(
        self,
        *,
        name: str,
        pet_id: str | None = None,
        columns: int = 8,
        rows: int = 11,
        cell_aspect: float = 208.0 / 192.0,
        look_start_row: int = 9,
        look_count: int = 16,
        animations: dict[str, dict] | None = None,
        png_data_url: str | None = None,
        svg_text: str | None = None,
    ) -> PetProfile:
        """Create or update a pet profile and store uploaded PNG/SVG artwork on disk."""
        custom = self._load_custom_map()
        pid = pet_id or _slugify(name)
        if not pet_id:
            base_slug = pid
            suffix = 2
            while pid in custom or pid in (DEFAULT_PET_ID, "pet"):
                pid = f"{base_slug}-{suffix}"
                suffix += 1

        pet_folder = self.pets_dir / pid
        pet_folder.mkdir(parents=True, exist_ok=True)

        existing = self.get_pet(pid) if (pid in custom or pid == DEFAULT_PET_ID) else None
        sprite_file = pet_folder / "sprite.png"
        if png_data_url:
            sprite_file.write_bytes(_decode_data_url(png_data_url))
            resolved_sprite = str(sprite_file)
        elif existing is not None:
            resolved_sprite = existing.sprite_path
        else:
            resolved_sprite = str(default_sprite_path())

        svg_path = existing.source_svg_path if existing is not None else None
        if svg_text:
            svg_file = pet_folder / "source.svg"
            svg_file.write_text(svg_text, encoding="utf-8")
            svg_path = str(svg_file)

        merged_anims = json.loads(json.dumps(existing.animations if existing else DEFAULT_PET_ANIMATIONS))
        if animations:
            for key, spec in animations.items():
                if key in merged_anims and isinstance(spec, dict):
                    merged_anims[key].update(spec)

        profile = PetProfile(
            pet_id=pid,
            name=name.strip() or pid,
            sprite_path=resolved_sprite,
            columns=max(1, int(columns)),
            rows=max(1, int(rows)),
            cell_aspect=float(cell_aspect) if cell_aspect > 0 else (208.0 / 192.0),
            look_start_row=max(0, int(look_start_row)),
            look_count=max(0, int(look_count)),
            animations=merged_anims,
            builtin=(pid == DEFAULT_PET_ID),
            source_svg_path=svg_path,
        )
        custom[pid] = profile.to_dict()
        self._save_custom_map(custom)
        return profile

    def delete_pet(self, pet_id: str) -> bool:
        """Delete a custom pet; built-in Madanyu cannot be deleted."""
        if pet_id == DEFAULT_PET_ID:
            return False
        custom = self._load_custom_map()
        if pet_id not in custom:
            return False
        del custom[pet_id]
        self._save_custom_map(custom)
        return True
