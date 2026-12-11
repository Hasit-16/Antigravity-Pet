"""Sprite sheet slicing and premultiplied BGRA conversion for Antigravity Pet."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFilter

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from .pets import PetProfile

GRID_COLUMNS = 8
GRID_ROWS = 11
LOOK_DIRECTIONS = 16


@dataclass(frozen=True)
class AnimationSpec:
    """Metadata describing one Antigravity Pet animation or pose group."""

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
    if np is not None:
        arr = np.frombuffer(rgba, dtype=np.uint8).reshape(-1, 4)
        a = arr[:, 3:4].astype(np.uint16)
        out = np.empty_like(arr)
        out[:, 0] = ((arr[:, 2].astype(np.uint16) * a[:, 0] + 127) // 255).astype(np.uint8)
        out[:, 1] = ((arr[:, 1].astype(np.uint16) * a[:, 0] + 127) // 255).astype(np.uint8)
        out[:, 2] = ((arr[:, 0].astype(np.uint16) * a[:, 0] + 127) // 255).astype(np.uint8)
        out[:, 3] = arr[:, 3]
        return out.tobytes()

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


def _cell_box(
    width: int,
    height: int,
    row: int,
    col: int,
    columns: int = GRID_COLUMNS,
    rows: int = GRID_ROWS,
) -> tuple[int, int, int, int]:
    """Return proportional pixel crop box for a sprite grid cell."""
    x0 = round(col * width / columns)
    x1 = round((col + 1) * width / columns)
    y0 = round(row * height / rows)
    y1 = round((row + 1) * height / rows)
    return (x0, y0, x1, y1)


def _bleed_rgb_into_transparent(rgba_img: Image.Image, passes: int = 2) -> Image.Image:
    """Fill transparent pixels' RGB with nearest opaque edge RGB to prevent dark haloing during resize."""
    if np is not None:
        arr = np.array(rgba_img, dtype=np.uint8)
        rgb = arr[:, :, :3].astype(np.uint16)
        valid = arr[:, :, 3] > 0
        for _ in range(passes):
            empty = ~valid
            if not np.any(empty):
                break
            sum_rgb = np.zeros_like(rgb, dtype=np.uint16)
            counts = np.zeros(valid.shape, dtype=np.uint16)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    ys_src = slice(max(0, -dy), rgb.shape[0] - max(0, dy))
                    xs_src = slice(max(0, -dx), rgb.shape[1] - max(0, dx))
                    ys_dst = slice(max(0, dy), rgb.shape[0] - max(0, -dy))
                    xs_dst = slice(max(0, dx), rgb.shape[1] - max(0, -dx))
                    v = valid[ys_src, xs_src]
                    sum_rgb[ys_dst, xs_dst] += rgb[ys_src, xs_src] * v[:, :, None]
                    counts[ys_dst, xs_dst] += v
            fill_mask = empty & (counts > 0)
            if not np.any(fill_mask):
                break
            rgb[fill_mask] = sum_rgb[fill_mask] // counts[fill_mask, None]
            valid |= fill_mask
        out = arr.copy()
        out[:, :, :3] = rgb.astype(np.uint8)
        return Image.fromarray(out, mode="RGBA")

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


_CELL_CACHE: dict[tuple[str, float, int, int], list[list[tuple[Image.Image, Image.Image]]]] = {}
_LOOK_BLINK_CACHE: dict[tuple[str, float, int, int, int, int], list[tuple[Image.Image, Image.Image]]] = {}


def synthesize_look_blink_channels(
    rgb_cell: Image.Image,
    alpha_cell: Image.Image,
) -> tuple[Image.Image, Image.Image]:
    """Generate a same-direction closed-eye variant for a look pose cell."""
    if np is None or cv2 is None:
        return rgb_cell, alpha_cell

    rgb_arr = np.array(rgb_cell, dtype=np.uint8)
    alpha = np.array(alpha_cell, dtype=np.uint8)
    h, w = alpha.shape
    rgb_i16 = rgb_arr.astype(np.int16)

    roi = np.zeros((h, w), dtype=bool)
    roi[int(h * 0.24) : int(h * 0.63), int(w * 0.24) : int(w * 0.78)] = True

    r_ch, g_ch, b_ch = rgb_i16[:, :, 0], rgb_i16[:, :, 1], rgb_i16[:, :, 2]
    neutral = (np.abs(r_ch - b_ch) < 24) & (np.abs(r_ch - g_ch) < 20)
    white = roi & (alpha > 200) & (r_ch > 218) & (g_ch > 218) & (b_ch > 215) & neutral
    fur_mask = (alpha > 220) & (b_ch > r_ch + 8) & (r_ch >= 162) & (r_ch < 210)
    blush_mask = (r_ch - g_ch > 22) & (r_ch - b_ch > 20)
    iris = roi & (alpha > 200) & (r_ch < 135) & (g_ch < 100) & (b_ch < 85)

    rad = max(2, round(w * 0.032))
    k_eye = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (rad * 2 + 1, rad * 2 + 1))
    white_dil = cv2.dilate(white.astype(np.uint8), k_eye) > 0
    eye_candidates = (white | (white_dil & iris)).astype(np.uint8)

    num, labels, stats, _ = cv2.connectedComponentsWithStats(eye_candidates, connectivity=8)
    min_area = max(6, round((w * h) * 0.0010))
    max_area = round((w * h) * 0.025)
    comps: list[tuple[int, int]] = []
    for lbl in range(1, num):
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        w_count = int(np.sum(white & (labels == lbl)))
        if min_area <= area <= max_area and w_count >= max(2, min_area // 4):
            comps.append((area, lbl))
    comps.sort(reverse=True)
    kept = comps[:2]
    if not kept:
        return rgb_cell, alpha_cell

    out_rgb = rgb_arr.copy()
    eye_boxes: list[tuple[int, int, int, int]] = []
    pad_rad = max(2, round(w * 0.022))
    k_pad = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pad_rad * 2 + 1, pad_rad * 2 + 1))
    ring_rad = max(4, round(w * 0.052))
    k_ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ring_rad * 2 + 1, ring_rad * 2 + 1))

    for _area, lbl in kept:
        comp = (labels == lbl).astype(np.uint8)
        ys, xs = np.where(comp > 0)
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        padded = cv2.dilate(comp, k_pad) > 0
        ring = (cv2.dilate(padded.astype(np.uint8), k_ring) > 0) & (~padded) & fur_mask
        if np.any(ring):
            fill_col = np.median(rgb_arr[ring], axis=0).astype(np.uint8)
        else:
            fill_col = np.array([174, 187, 200], dtype=np.uint8)
        clean_mask = (comp > 0) | (padded & (~fur_mask) & (~blush_mask))
        out_rgb[clean_mask] = fill_col
        eye_boxes.append((x0, y0, x1, y1))

    out_rgba = Image.fromarray(out_rgb, mode="RGB").convert("RGBA")
    out_rgba.putalpha(alpha_cell)

    ss = 4
    overlay = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    stroke_w = max(4, round(w * 0.017 * ss))
    for x0, y0, x1, y1 in eye_boxes:
        ew = max(4, x1 - x0 + 1)
        eh = max(4, y1 - y0 + 1)
        cy = (y0 + y1) / 2.0 + eh * 0.10
        pad_x = max(1.0, ew * 0.08)
        draw.arc(
            ((x0 + pad_x) * ss, (cy - eh * 0.30) * ss, (x1 - pad_x) * ss, (cy + eh * 0.30) * ss),
            start=12,
            end=168,
            fill=(88, 52, 34, 255),
            width=stroke_w,
        )
    out_rgba.alpha_composite(overlay.resize((w, h), Image.Resampling.LANCZOS))
    return out_rgba.convert("RGB"), out_rgba.getchannel("A")


def _get_cached_look_blink_channels(
    path: Path,
    grid: list[list[tuple[Image.Image, Image.Image]]],
    cols: int,
    rows: int,
    look_start_row: int,
    look_count: int,
) -> list[tuple[Image.Image, Image.Image]]:
    """Return cached synthesized blink (rgb, alpha) channels for look poses."""
    if look_count <= 0 or look_start_row >= rows:
        return []
    stat = path.stat()
    key = (str(path.resolve()), stat.st_mtime, cols, rows, look_start_row, look_count)
    if key in _LOOK_BLINK_CACHE:
        return _LOOK_BLINK_CACHE[key]

    blinks: list[tuple[Image.Image, Image.Image]] = []
    for idx in range(look_count):
        r = look_start_row + (idx // cols)
        c = idx % cols
        if r >= rows:
            break
        rgb_c, alpha_c = grid[r][c]
        blinks.append(synthesize_look_blink_channels(rgb_c, alpha_c))

    if len(_LOOK_BLINK_CACHE) > 8:
        _LOOK_BLINK_CACHE.clear()
    _LOOK_BLINK_CACHE[key] = blinks
    return blinks


def _get_cached_grid_channels(
    path: Path,
    cols: int,
    rows: int,
    edge_smoothing: bool,
) -> tuple[tuple[int, int], list[list[tuple[Image.Image, Image.Image]]]]:
    """Return cached (rgb_image, alpha_image) grid cells for instant resizing."""
    stat = path.stat()
    key = (str(path.resolve()), stat.st_mtime, cols, rows)
    if key in _CELL_CACHE:
        with Image.open(path) as img:
            return img.size, _CELL_CACHE[key]

    with Image.open(path) as img:
        rgba_sheet = img.convert("RGBA")
    sheet_w, sheet_h = rgba_sheet.size
    if edge_smoothing:
        rgba_sheet = _bleed_rgb_into_transparent(rgba_sheet, passes=2)
    rgb_sheet = rgba_sheet.convert("RGB")
    alpha_sheet = rgba_sheet.getchannel("A")

    grid: list[list[tuple[Image.Image, Image.Image]]] = []
    for r in range(rows):
        row_cells: list[tuple[Image.Image, Image.Image]] = []
        for c in range(cols):
            box = _cell_box(sheet_w, sheet_h, r, c, cols, rows)
            row_cells.append((rgb_sheet.crop(box), alpha_sheet.crop(box)))
        grid.append(row_cells)

    if len(_CELL_CACHE) > 8:
        _CELL_CACHE.clear()
    _CELL_CACHE[key] = grid
    return (sheet_w, sheet_h), grid


def _resize_channels(
    rgb_cell: Image.Image,
    alpha_cell: Image.Image,
    target_width: int,
    target_height: int,
    edge_smoothing: bool = True,
) -> Image.Image:
    """Resize separated RGB and alpha channels cleanly without haloing."""
    src_w, src_h = rgb_cell.size
    if (src_w, src_h) == (target_width, target_height):
        out = rgb_cell.copy()
        out.putalpha(alpha_cell)
        return out
    rgb = rgb_cell.resize((target_width, target_height), Image.Resampling.LANCZOS)
    alpha = alpha_cell.resize((target_width, target_height), Image.Resampling.BICUBIC)
    if edge_smoothing and target_width > src_w:
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.8, percent=115, threshold=2))
        alpha = alpha.point(lambda v: 0 if v < 8 else v)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def build_specs_from_profile(
    profile: "PetProfile",
    timing_overrides: dict[str, list[int]] | None = None,
) -> dict[str, AnimationSpec]:
    """Build AnimationSpec mapping from a PetProfile and optional user timing overrides."""
    specs: dict[str, AnimationSpec] = {}
    overrides = timing_overrides or {}
    for name, default_spec in ANIMATION_SPECS.items():
        cfg = profile.animations.get(name, {})
        row = int(cfg.get("row", default_spec.row))
        durations = cfg.get("durations_ms", list(default_spec.frame_durations_ms))
        if name in overrides and isinstance(overrides[name], list) and overrides[name]:
            durations = overrides[name]
        clean_durations = tuple(max(30, int(d)) for d in durations)
        loop = bool(cfg.get("loop", default_spec.loop))
        specs[name] = AnimationSpec(
            name=name,
            label=default_spec.label,
            row=row,
            frame_durations_ms=clean_durations,
            loop=loop,
        )
    return specs


class SpriteSheet:
    """Sliced animation frames and 16-direction look poses for a desktop pet."""

    def __init__(
        self,
        animations: dict[str, list[SpriteFrame]],
        look_poses: list[SpriteFrame],
        frame_width: int,
        frame_height: int,
        source_size: tuple[int, int],
        specs: dict[str, AnimationSpec] | None = None,
        look_blink_poses: list[SpriteFrame] | None = None,
    ) -> None:
        self.animations = animations
        self.look_poses = look_poses
        self.look_blink_poses = look_blink_poses if look_blink_poses is not None else list(look_poses)
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.source_size = source_size
        self.specs = specs or dict(ANIMATION_SPECS)

    @classmethod
    def load(
        cls,
        path: Path,
        target_width: int = 128,
        target_height: int = 139,
        edge_smoothing: bool = True,
    ) -> "SpriteSheet":
        """Load and slice the 8x11 RGBA sprite sheet into uniformly sized frames."""
        (sheet_w, sheet_h), grid = _get_cached_grid_channels(path, GRID_COLUMNS, GRID_ROWS, edge_smoothing)
        blink_grid = _get_cached_look_blink_channels(path, grid, GRID_COLUMNS, GRID_ROWS, 9, LOOK_DIRECTIONS)

        def _make_frame(rgb_c: Image.Image, alpha_c: Image.Image) -> SpriteFrame:
            cell = _resize_channels(rgb_c, alpha_c, target_width, target_height, edge_smoothing=edge_smoothing)
            raw_rgba = cell.tobytes("raw", "RGBA")
            return SpriteFrame(
                width=target_width,
                height=target_height,
                rgba=raw_rgba,
                premultiplied_bgra=rgba_to_premultiplied_bgra(raw_rgba),
            )

        def slice_and_resize(row: int, col: int) -> SpriteFrame:
            rgb_c, alpha_c = grid[row][col]
            return _make_frame(rgb_c, alpha_c)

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

        look_blink_poses = [_make_frame(rgb_c, alpha_c) for rgb_c, alpha_c in blink_grid]

        return cls(
            animations=animations,
            look_poses=look_poses,
            frame_width=target_width,
            frame_height=target_height,
            source_size=(sheet_w, sheet_h),
            specs=dict(ANIMATION_SPECS),
            look_blink_poses=look_blink_poses,
        )

    @classmethod
    def load_profile(
        cls,
        profile: "PetProfile",
        target_width: int,
        target_height: int,
        edge_smoothing: bool = True,
        timing_overrides: dict[str, list[int]] | None = None,
    ) -> "SpriteSheet":
        """Load and slice any custom PetProfile sprite sheet safely."""
        cols = max(1, profile.columns)
        rows = max(1, profile.rows)
        sprite_path = Path(profile.sprite_path)
        (sheet_w, sheet_h), grid = _get_cached_grid_channels(sprite_path, cols, rows, edge_smoothing)
        blink_grid = _get_cached_look_blink_channels(
            sprite_path, grid, cols, rows, profile.look_start_row, profile.look_count
        )
        specs = build_specs_from_profile(profile, timing_overrides=timing_overrides)

        def _make_frame(rgb_c: Image.Image, alpha_c: Image.Image) -> SpriteFrame:
            cell = _resize_channels(rgb_c, alpha_c, target_width, target_height, edge_smoothing=edge_smoothing)
            raw_rgba = cell.tobytes("raw", "RGBA")
            return SpriteFrame(
                width=target_width,
                height=target_height,
                rgba=raw_rgba,
                premultiplied_bgra=rgba_to_premultiplied_bgra(raw_rgba),
            )

        def slice_and_resize(row: int, col: int) -> SpriteFrame:
            safe_row = min(max(0, row), rows - 1)
            safe_col = min(max(0, col), cols - 1)
            rgb_c, alpha_c = grid[safe_row][safe_col]
            return _make_frame(rgb_c, alpha_c)

        animations: dict[str, list[SpriteFrame]] = {}
        for name, spec in specs.items():
            count = min(spec.frame_count, cols)
            animations[name] = [slice_and_resize(spec.row, col) for col in range(count)]
            if len(animations[name]) != spec.frame_count:
                specs[name] = AnimationSpec(
                    name=spec.name,
                    label=spec.label,
                    row=spec.row,
                    frame_durations_ms=spec.frame_durations_ms[: len(animations[name])],
                    loop=spec.loop,
                )

        look_poses: list[SpriteFrame] = []
        if profile.look_count > 0 and profile.look_start_row < rows:
            for idx in range(profile.look_count):
                r = profile.look_start_row + (idx // cols)
                c = idx % cols
                if r >= rows:
                    break
                look_poses.append(slice_and_resize(r, c))

        look_blink_poses = [_make_frame(rgb_c, alpha_c) for rgb_c, alpha_c in blink_grid]

        return cls(
            animations=animations,
            look_poses=look_poses,
            frame_width=target_width,
            frame_height=target_height,
            source_size=(sheet_w, sheet_h),
            specs=specs,
            look_blink_poses=look_blink_poses,
        )

    def get_frame(self, animation_name: str, frame_index: int) -> SpriteFrame:
        """Return the frame for a named animation or look pose (`look_0`..`look_15` / `look_blink_*`)."""
        if animation_name.startswith("look_blink_"):
            if self.look_blink_poses:
                sector = int(animation_name.split("_", 2)[2]) % len(self.look_blink_poses)
                return self.look_blink_poses[sector]
            if self.look_poses:
                sector = int(animation_name.split("_", 2)[2]) % len(self.look_poses)
                return self.look_poses[sector]
            return self.animations["idle"][0]
        if animation_name.startswith("look_"):
            if self.look_poses:
                sector = int(animation_name.split("_", 1)[1]) % len(self.look_poses)
                return self.look_poses[sector]
            return self.animations["idle"][0]
        frames = self.animations[animation_name]
        return frames[frame_index % len(frames)]
