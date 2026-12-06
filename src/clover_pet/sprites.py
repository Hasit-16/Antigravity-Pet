"""Sprite sheet slicing and premultiplied BGRA conversion for Clover."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFilter

GRID_COLUMNS = 8
GRID_ROWS = 11
LOOK_DIRECTIONS = 16


@dataclass(frozen=True)
class AnimationSpec:
    """Metadata describing one Clover animation or pose group."""

    name: str
    label: str
    row: int
    frame_durations_ms: tuple[int, ...]
    loop: bool

    @property
    def frame_count(self) -> int:
        return len(self.frame_durations_ms)

    @property
    def total_duration_ms(self) -> int:
        return sum(self.frame_durations_ms)


ANIMATION_SPECS: dict[str, AnimationSpec] = {
    "idle": AnimationSpec("idle", "Idle & Blink", row=0, frame_durations_ms=(280, 110, 110, 140, 140, 320), loop=True),
    "run_right": AnimationSpec("run_right", "Run Right", row=1, frame_durations_ms=(120, 120, 120, 120, 120, 120, 120, 220), loop=True),
    "run_left": AnimationSpec("run_left", "Run Left", row=2, frame_durations_ms=(120, 120, 120, 120, 120, 120, 120, 220), loop=True),
    "wave": AnimationSpec("wave", "Wave", row=3, frame_durations_ms=(140, 140, 140, 280), loop=False),
    "jump": AnimationSpec("jump", "Jump", row=4, frame_durations_ms=(140, 140, 140, 140, 280), loop=False),
    "failed": AnimationSpec("failed", "Oops / Failed", row=5, frame_durations_ms=(140, 140, 140, 140, 140, 140, 140, 240), loop=True),
    "waiting": AnimationSpec("waiting", "Waiting (Expectant)", row=6, frame_durations_ms=(150, 150, 150, 150, 150, 260), loop=True),
    "working": AnimationSpec("working", "Working (Focused)", row=7, frame_durations_ms=(120, 120, 120, 120, 120, 220), loop=True),
    "review": AnimationSpec("review", "Review (Curious)", row=8, frame_durations_ms=(150, 150, 150, 150, 150, 280), loop=True),
}


def resolve_frame_index(spec: AnimationSpec, elapsed_seconds: float, loop_override: bool | None = None) -> int:
    """Resolve the active frame index honoring exact per-frame millisecond durations."""
    elapsed_ms = max(0.0, elapsed_seconds * 1000.0)
    should_loop = spec.loop if loop_override is None else loop_override
    total_ms = spec.total_duration_ms
    if total_ms <= 0:
        return 0
    if should_loop:
        elapsed_ms = elapsed_ms % total_ms
    elif elapsed_ms >= total_ms:
        return spec.frame_count - 1

    cumulative = 0
    for idx, dur in enumerate(spec.frame_durations_ms):
        cumulative += dur
        if elapsed_ms < cumulative:
            return idx
    return spec.frame_count - 1

TEST_ANIMATION_MENU_ORDER: list[tuple[str, str]] = [
    ("idle", "Idle & Blink"),
    ("working", "Working (Focused)"),
    ("waiting", "Waiting (Expectant)"),
    ("review", "Review (Curious)"),
    ("failed", "Failed (Droopy)"),
    ("run_right", "Run Right"),
    ("run_left", "Run Left"),
    ("wave", "Wave"),
    ("jump", "Jump"),
    ("look_sweep", "Look 16-Dir Sweep"),
]


@dataclass(frozen=True)
class SpriteFrame:
    """Single resized sprite frame in RGBA and premultiplied BGRA byte format."""

    width: int
    height: int
    rgba: bytes
    premultiplied_bgra: bytes


def rgba_to_premultiplied_bgra(rgba: bytes) -> bytes:
    """Convert tightly packed RGBA bytes into premultiplied BGRA bytes for Win32 DIBs."""
    out = bytearray(len(rgba))
    for i in range(0, len(rgba), 4):
        r = rgba[i]
        g = rgba[i + 1]
        b = rgba[i + 2]
        a = rgba[i + 3]
        if a == 0:
            continue
        if a == 255:
            out[i] = b
            out[i + 1] = g
            out[i + 2] = r
            out[i + 3] = 255
        else:
            out[i] = (b * a + 127) // 255
            out[i + 1] = (g * a + 127) // 255
            out[i + 2] = (r * a + 127) // 255
            out[i + 3] = a
    return bytes(out)


def _cell_box(width: int, height: int, row: int, col: int) -> tuple[int, int, int, int]:
    """Return proportional pixel crop box for an 8x11 sprite grid cell."""
    x0 = round(col * width / GRID_COLUMNS)
    x1 = round((col + 1) * width / GRID_COLUMNS)
    y0 = round(row * height / GRID_ROWS)
    y1 = round((row + 1) * height / GRID_ROWS)
    return (x0, y0, x1, y1)


def _bleed_rgb_into_transparent(rgba_img: Image.Image, passes: int = 3) -> Image.Image:
    """Fill transparent pixels' RGB with nearest opaque edge RGB to prevent dark haloing during resize."""
    w, h = rgba_img.size
    px = rgba_img.load()
    for _ in range(passes):
        updates: list[tuple[int, int, tuple[int, int, int, int]]] = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a > 0:
                    continue
                sum_r = sum_g = sum_b = count = 0
                for dy in (-1, 0, 1):
                    ny = y + dy
                    if ny < 0 or ny >= h:
                        continue
                    for dx in (-1, 0, 1):
                        nx = x + dx
                        if nx < 0 or nx >= w or (dx == 0 and dy == 0):
                            continue
                        nr, ng, nb, na = px[nx, ny]
                        if na > 0:
                            sum_r += nr
                            sum_g += ng
                            sum_b += nb
                            count += 1
                if count > 0:
                    updates.append((x, y, (sum_r // count, sum_g // count, sum_b // count, 0)))
        if not updates:
            break
        for x, y, val in updates:
            px[x, y] = val
    return rgba_img


def _resize_crisp_rgba(cell: Image.Image, target_width: int, target_height: int) -> Image.Image:
    """Resize an RGBA sprite frame cleanly without black-halo bleed or soft outlines."""
    if cell.size == (target_width, target_height):
        return cell
    src_w, _src_h = cell.size
    padded = _bleed_rgb_into_transparent(cell.copy(), passes=3)
    rgb = padded.convert("RGB").resize((target_width, target_height), Image.Resampling.LANCZOS)
    alpha = cell.getchannel("A").resize((target_width, target_height), Image.Resampling.BICUBIC)
    if target_width > src_w:
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.8, percent=115, threshold=2))
        alpha = alpha.point(lambda v: 0 if v < 8 else v)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


class SpriteSheet:
    """Sliced Clover animation frames and 16-direction look poses."""

    def __init__(
        self,
        animations: dict[str, list[SpriteFrame]],
        look_poses: list[SpriteFrame],
        frame_width: int,
        frame_height: int,
        source_size: tuple[int, int],
    ) -> None:
        self.animations = animations
        self.look_poses = look_poses
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.source_size = source_size

    @classmethod
    def load(
        cls,
        path: Path,
        target_width: int = 128,
        target_height: int = 139,
    ) -> "SpriteSheet":
        """Load and slice the 8x11 RGBA sprite sheet into uniformly sized frames."""
        with Image.open(path) as img:
            rgba_sheet = img.convert("RGBA")
        sheet_w, sheet_h = rgba_sheet.size

        def slice_and_resize(row: int, col: int) -> SpriteFrame:
            cell = rgba_sheet.crop(_cell_box(sheet_w, sheet_h, row, col))
            cell = _resize_crisp_rgba(cell, target_width, target_height)
            raw_rgba = cell.tobytes("raw", "RGBA")
            return SpriteFrame(
                width=target_width,
                height=target_height,
                rgba=raw_rgba,
                premultiplied_bgra=rgba_to_premultiplied_bgra(raw_rgba),
            )

        animations: dict[str, list[SpriteFrame]] = {}
        for name, spec in ANIMATION_SPECS.items():
            animations[name] = [
                slice_and_resize(spec.row, col) for col in range(spec.frame_count)
            ]

        look_poses: list[SpriteFrame] = []
        for idx in range(LOOK_DIRECTIONS):
            row = 9 + (idx // GRID_COLUMNS)
            col = idx % GRID_COLUMNS
            look_poses.append(slice_and_resize(row, col))

        return cls(
            animations=animations,
            look_poses=look_poses,
            frame_width=target_width,
            frame_height=target_height,
            source_size=(sheet_w, sheet_h),
        )

    def get_frame(self, animation_name: str, frame_index: int) -> SpriteFrame:
        """Return the frame for a named animation or look pose (`look_0`..`look_15`)."""
        if animation_name.startswith("look_"):
            sector = int(animation_name.split("_", 1)[1]) % LOOK_DIRECTIONS
            return self.look_poses[sector]
        frames = self.animations[animation_name]
        return frames[frame_index % len(frames)]
