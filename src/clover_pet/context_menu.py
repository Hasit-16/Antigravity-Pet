"""Custom dark rounded layered context menu for Antigravity Pet."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from ctypes import wintypes
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from .sprites import rgba_to_premultiplied_bgra

WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5

HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

WM_ACTIVATE = 0x0006
WA_INACTIVE = 0
WM_KEYDOWN = 0x0100
VK_ESCAPE = 0x1B
VK_LBUTTON = 0x01
WM_MOUSEMOVE = 0x0200
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_MOUSELEAVE = 0x02A3

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0
MONITOR_DEFAULTTONEAREST = 0x00000002

SHADOW_PAD = 6
CORNER_RADIUS = 12
HEADER_HEIGHT = 38
ROW_HEIGHT = 30
DIVIDER_HEIGHT = 9
MENU_MIN_WIDTH = 236
SUBMENU_MIN_WIDTH = 188

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HCURSOR),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", wintypes.DWORD),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


def _configure_signatures() -> None:
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM

    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND

    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT

    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL

    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    user32.UpdateLayeredWindow.argtypes = [
        wintypes.HWND,
        wintypes.HDC,
        ctypes.POINTER(POINT),
        ctypes.POINTER(SIZE),
        wintypes.HDC,
        ctypes.POINTER(POINT),
        wintypes.COLORREF,
        ctypes.POINTER(BLENDFUNCTION),
        wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL

    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC

    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int

    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadCursorW.restype = wintypes.HCURSOR

    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL

    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short

    user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HANDLE

    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL

    user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
    user32.TrackMouseEvent.restype = wintypes.BOOL

    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC

    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.POINTER(BITMAPINFO),
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP

    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ

    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL


_configure_signatures()


@dataclass(frozen=True)
class MenuEntry:
    """Single item or separator inside a custom dark menu panel."""

    cmd_id: int = 0
    label: str = ""
    toggle: bool | None = None
    radio_checked: bool | None = None
    submenu: tuple["MenuEntry", ...] | None = None
    danger: bool = False
    is_divider: bool = False


@dataclass(frozen=True)
class PanelGeometry:
    """Computed panel size and clickable row hitboxes."""

    width: int
    height: int
    row_rects: tuple[tuple[int, int, int, int, int], ...]  # (entry_idx, x0, y0, x1, y1)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = ("segoeuib.ttf", "segoeui.ttf") if bold else ("segoeui.ttf",)
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def compute_panel_geometry(
    entries: tuple[MenuEntry, ...],
    header_title: str | None = None,
    min_width: int = MENU_MIN_WIDTH,
) -> PanelGeometry:
    """Calculate card width, height, and hit-test rectangles for a menu panel."""
    font = _load_font(13, bold=False)
    header_font = _load_font(12, bold=True)
    probe = Image.new("RGBA", (1, 1))
    draw = ImageDraw.Draw(probe)

    max_text_w = 0
    for entry in entries:
        if entry.is_divider:
            continue
        bbox = draw.textbbox((0, 0), entry.label, font=font)
        extra = 52 if (entry.toggle is not None or entry.submenu is not None) else 28
        if entry.radio_checked is not None:
            extra = max(extra, 34)
        max_text_w = max(max_text_w, (bbox[2] - bbox[0]) + extra + 26)

    if header_title:
        hbox = draw.textbbox((0, 0), header_title, font=header_font)
        max_text_w = max(max_text_w, (hbox[2] - hbox[0]) + 48)

    card_w = max(min_width, max_text_w)
    y = SHADOW_PAD + (HEADER_HEIGHT if header_title else 6)
    rects: list[tuple[int, int, int, int, int]] = []

    for idx, entry in enumerate(entries):
        if entry.is_divider:
            y += DIVIDER_HEIGHT
            continue
        rects.append((idx, SHADOW_PAD + 6, y + 1, SHADOW_PAD + card_w - 6, y + ROW_HEIGHT - 1))
        y += ROW_HEIGHT

    card_h = (y + 6) - SHADOW_PAD
    return PanelGeometry(
        width=card_w + SHADOW_PAD * 2,
        height=card_h + SHADOW_PAD * 2,
        row_rects=tuple(rects),
    )


def hit_test_entry(geometry: PanelGeometry, local_x: int, local_y: int) -> int | None:
    """Return the index in `entries` under `(local_x, local_y)`, or None."""
    for entry_idx, x0, y0, x1, y1 in geometry.row_rects:
        if x0 <= local_x <= x1 and y0 <= local_y <= y1:
            return entry_idx
    return None


def place_menu_in_work_area(
    anchor_x: int,
    anchor_y: int,
    panel_w: int,
    panel_h: int,
    work_rect: tuple[int, int, int, int],
) -> tuple[int, int]:
    """Place main menu near cursor without clipping outside the monitor work area."""
    left, top, right, bottom = work_rect
    x = anchor_x - SHADOW_PAD
    y = anchor_y - SHADOW_PAD
    if x + panel_w > right:
        x = max(left, anchor_x - panel_w + SHADOW_PAD)
    if y + panel_h > bottom:
        y = max(top, anchor_y - panel_h + SHADOW_PAD)
    x = max(left, min(x, right - panel_w))
    y = max(top, min(y, bottom - panel_h))
    return (x, y)


def place_submenu_in_work_area(
    parent_x: int,
    parent_w: int,
    row_screen_y: int,
    sub_w: int,
    sub_h: int,
    work_rect: tuple[int, int, int, int],
) -> tuple[int, int]:
    """Place submenu to the right of the parent panel, flipping left if near the edge."""
    left, top, right, bottom = work_rect
    x = parent_x + parent_w - SHADOW_PAD * 2 - 2
    if x + sub_w > right:
        x = max(left, parent_x - sub_w + SHADOW_PAD * 2 + 2)
    y = max(top, min(row_screen_y - 6 - SHADOW_PAD, bottom - sub_h))
    return (x, y)


def render_menu_panel_bgra(
    entries: tuple[MenuEntry, ...],
    geometry: PanelGeometry,
    hovered_idx: int | None = None,
    header_title: str | None = None,
    status_color: tuple[int, int, int, int] = (93, 211, 158, 255),
) -> bytes:
    """Render a dark rounded Antigravity-themed menu panel to premultiplied BGRA bytes."""
    w, h = geometry.width, geometry.height
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for spread, alpha in ((4, 38), (2, 70)):
        draw.rounded_rectangle(
            (SHADOW_PAD - spread + 1, SHADOW_PAD - spread + 2, w - SHADOW_PAD + spread - 1, h - SHADOW_PAD + spread),
            radius=CORNER_RADIUS + spread,
            fill=(0, 0, 0, alpha),
        )

    card_x0 = SHADOW_PAD
    card_y0 = SHADOW_PAD
    card_x1 = w - SHADOW_PAD - 1
    card_y1 = h - SHADOW_PAD - 1

    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y1),
        radius=CORNER_RADIUS,
        fill=(21, 24, 33, 248),
        outline=(46, 53, 74, 255),
        width=1,
    )

    font = _load_font(13, bold=False)
    header_font = _load_font(12, bold=True)

    y = card_y0
    if header_title:
        draw.rounded_rectangle(
            (card_x0 + 1, card_y0 + 1, card_x1 - 1, card_y0 + HEADER_HEIGHT - 2),
            radius=CORNER_RADIUS - 1,
            fill=(27, 31, 44, 255),
        )
        draw.rectangle(
            (card_x0 + 1, card_y0 + HEADER_HEIGHT - 12, card_x1 - 1, card_y0 + HEADER_HEIGHT - 2),
            fill=(27, 31, 44, 255),
        )
        draw.line(
            (card_x0 + 1, card_y0 + HEADER_HEIGHT - 1, card_x1 - 1, card_y0 + HEADER_HEIGHT - 1),
            fill=(40, 46, 64, 255),
            width=1,
        )
        dot_x = card_x0 + 15
        dot_y = card_y0 + HEADER_HEIGHT // 2
        draw.ellipse((dot_x - 4, dot_y - 4, dot_x + 4, dot_y + 4), fill=status_color)
        draw.text((dot_x + 11, card_y0 + 11), header_title, font=header_font, fill=(238, 241, 247, 255))
        y += HEADER_HEIGHT
    else:
        y += 6

    rect_map = {idx: (x0, y0, x1, y1) for idx, x0, y0, x1, y1 in geometry.row_rects}

    for idx, entry in enumerate(entries):
        if entry.is_divider:
            line_y = y + DIVIDER_HEIGHT // 2
            draw.line((card_x0 + 10, line_y, card_x1 - 10, line_y), fill=(40, 46, 64, 255), width=1)
            y += DIVIDER_HEIGHT
            continue

        x0, r_y0, x1, r_y1 = rect_map[idx]
        is_hovered = hovered_idx == idx
        if is_hovered:
            pill_fill = (56, 36, 42, 255) if entry.danger else (37, 47, 70, 255)
            draw.rounded_rectangle((x0, r_y0, x1, r_y1), radius=7, fill=pill_fill)

        if entry.danger:
            text_color = (255, 162, 155, 255) if is_hovered else (242, 139, 130, 255)
        else:
            text_color = (186, 214, 255, 255) if is_hovered else (232, 236, 245, 255)

        text_x = x0 + 10
        if entry.radio_checked is not None:
            if entry.radio_checked:
                cy = (r_y0 + r_y1) // 2
                draw.ellipse((x0 + 9, cy - 3, x0 + 15, cy + 3), fill=(138, 180, 248, 255))
            text_x = x0 + 23

        draw.text((text_x, r_y0 + 6), entry.label, font=font, fill=text_color)

        if entry.toggle is not None:
            sw_w, sw_h = 28, 16
            sx0 = x1 - sw_w - 8
            sy0 = (r_y0 + r_y1 - sw_h) // 2
            track_fill = (138, 180, 248, 255) if entry.toggle else (45, 51, 70, 255)
            draw.rounded_rectangle((sx0, sy0, sx0 + sw_w, sy0 + sw_h), radius=8, fill=track_fill)
            knob_x = sx0 + sw_w - 13 if entry.toggle else sx0 + 3
            knob_fill = (15, 20, 32, 255) if entry.toggle else (175, 184, 204, 255)
            draw.ellipse((knob_x, sy0 + 3, knob_x + 10, sy0 + 13), fill=knob_fill)
        elif entry.submenu is not None:
            cx = x1 - 14
            cy = (r_y0 + r_y1) // 2
            chev_col = (186, 214, 255, 255) if is_hovered else (142, 152, 176, 255)
            draw.line((cx - 3, cy - 4, cx + 2, cy, cx - 3, cy + 4), fill=chev_col, width=2)

        y += ROW_HEIGHT

    return rgba_to_premultiplied_bgra(img.tobytes("raw", "RGBA"))


def _monitor_work_area_at(x: int, y: int) -> tuple[int, int, int, int]:
    hmon = user32.MonitorFromPoint(POINT(x, y), MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        r = mi.rcWork
        return (r.left, r.top, r.right, r.bottom)
    return (0, 0, 1920, 1080)


class _LayeredMenuPanel:
    """Single Win32 layered popup panel backing either the root menu or its submenu."""

    def __init__(self, hinstance: wintypes.HINSTANCE, class_name: str, noactivate: bool) -> None:
        self._hinstance = hinstance
        self._class_name = class_name
        self._noactivate = noactivate
        self.hwnd: wintypes.HWND | None = None
        self._wndproc_ref: WNDPROC | None = None
        self._screen_dc: wintypes.HDC | None = None
        self._mem_dc: wintypes.HDC | None = None
        self._hbmp: wintypes.HBITMAP | None = None
        self._old_bmp: wintypes.HGDIOBJ | None = None
        self._bits_ptr = ctypes.c_void_p()

        self.entries: tuple[MenuEntry, ...] = ()
        self.geometry = PanelGeometry(10, 10, ())
        self.header_title: str | None = None
        self.hovered_idx: int | None = None
        self.x = 0
        self.y = 0
        self.visible = False

        self.on_hover: Callable[[int | None], None] | None = None
        self.on_click: Callable[[int], None] | None = None
        self.on_deactivate: Callable[[int], None] | None = None
        self.on_escape: Callable[[], None] | None = None

    def ensure_created(self) -> None:
        if self.hwnd:
            return
        self._wndproc_ref = WNDPROC(self._wnd_proc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = self._hinstance
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = self._class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        ex_style = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        if self._noactivate:
            ex_style |= WS_EX_NOACTIVATE

        self.hwnd = user32.CreateWindowExW(
            ex_style,
            self._class_name,
            "",
            WS_POPUP,
            0,
            0,
            10,
            10,
            None,
            None,
            self._hinstance,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self._screen_dc = user32.GetDC(None)
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)

    def show_panel(
        self,
        entries: tuple[MenuEntry, ...],
        x: int,
        y: int,
        geometry: PanelGeometry,
        header_title: str | None = None,
    ) -> None:
        self.ensure_created()
        self.entries = entries
        self.geometry = geometry
        self.header_title = header_title
        self.hovered_idx = None
        self.x = x
        self.y = y
        self._redraw()
        user32.SetWindowPos(
            self.hwnd,
            wintypes.HWND(HWND_TOPMOST),
            x,
            y,
            geometry.width,
            geometry.height,
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
        self.visible = True

    def contains_point(self, screen_x: int, screen_y: int) -> bool:
        if not self.visible:
            return False
        return (
            self.x <= screen_x <= self.x + self.geometry.width
            and self.y <= screen_y <= self.y + self.geometry.height
        )

    def hide(self) -> None:
        if self.hwnd and self.visible:
            user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False
        self.hovered_idx = None

    def destroy(self) -> None:
        self.hide()
        if self._mem_dc and self._old_bmp:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
            self._old_bmp = None
        if self._hbmp:
            gdi32.DeleteObject(self._hbmp)
            self._hbmp = None
        if self._mem_dc:
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = None
        if self._screen_dc:
            user32.ReleaseDC(None, self._screen_dc)
            self._screen_dc = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

    def _redraw(self) -> None:
        if not self.hwnd or not self._mem_dc:
            return
        w, h = self.geometry.width, self.geometry.height
        bgra = render_menu_panel_bgra(
            self.entries,
            self.geometry,
            hovered_idx=self.hovered_idx,
            header_title=self.header_title,
        )

        if self._old_bmp:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
            self._old_bmp = None
        if self._hbmp:
            gdi32.DeleteObject(self._hbmp)
            self._hbmp = None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self._hbmp = gdi32.CreateDIBSection(
            self._mem_dc,
            ctypes.byref(bmi),
            DIB_RGB_COLORS,
            ctypes.byref(self._bits_ptr),
            None,
            0,
        )
        self._old_bmp = gdi32.SelectObject(self._mem_dc, self._hbmp)
        ctypes.memmove(self._bits_ptr, bgra, len(bgra))

        pt_dst = POINT(self.x, self.y)
        sz = SIZE(w, h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self.hwnd,
            self._screen_dc,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            self._mem_dc,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )

    def _wnd_proc(
        self,
        hwnd: wintypes.HWND,
        msg: wintypes.UINT,
        wparam: wintypes.WPARAM,
        lparam: wintypes.LPARAM,
    ) -> LRESULT:
        if msg == WM_MOUSEMOVE:
            lx = ctypes.c_short(int(lparam) & 0xFFFF).value
            ly = ctypes.c_short((int(lparam) >> 16) & 0xFFFF).value
            tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), 0x00000002, hwnd, 0)
            user32.TrackMouseEvent(ctypes.byref(tme))
            idx = hit_test_entry(self.geometry, lx, ly)
            if idx != self.hovered_idx:
                self.hovered_idx = idx
                self._redraw()
            if self.on_hover is not None:
                self.on_hover(idx)
            return 0

        if msg == WM_MOUSELEAVE:
            if self.hovered_idx is not None:
                self.hovered_idx = None
                self._redraw()
            return 0

        if msg in (WM_LBUTTONUP, WM_RBUTTONUP):
            lx = ctypes.c_short(int(lparam) & 0xFFFF).value
            ly = ctypes.c_short((int(lparam) >> 16) & 0xFFFF).value
            idx = hit_test_entry(self.geometry, lx, ly)
            if idx is not None and self.on_click is not None:
                self.on_click(idx)
            return 0

        if msg == WM_KEYDOWN and int(wparam) == VK_ESCAPE:
            if self.on_escape is not None:
                self.on_escape()
            return 0

        if msg == WM_ACTIVATE and (int(wparam) & 0xFFFF) == WA_INACTIVE:
            if self.on_deactivate is not None:
                self.on_deactivate(int(lparam))
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


class DarkContextMenu:
    """Two-level dark rounded context menu with hover submenus and outside-click dismiss."""

    def __init__(self, hinstance: wintypes.HINSTANCE, on_select: Callable[[int], None]) -> None:
        self._on_select = on_select
        self._main = _LayeredMenuPanel(hinstance, "CloverDarkMenuMain", noactivate=False)
        self._sub = _LayeredMenuPanel(hinstance, "CloverDarkMenuSub", noactivate=True)
        self._active_sub_parent_idx: int | None = None
        self._work_rect = (0, 0, 1920, 1080)
        self._opening = False
        self._was_lbutton_down = False

        self._main.on_hover = self._handle_main_hover
        self._main.on_click = self._handle_main_click
        self._main.on_deactivate = self._handle_deactivate
        self._main.on_escape = self.close

        self._sub.on_click = self._handle_sub_click
        self._sub.on_escape = self.close

    @property
    def is_open(self) -> bool:
        return self._main.visible

    def open_at(
        self,
        anchor_x: int,
        anchor_y: int,
        entries: tuple[MenuEntry, ...],
        header_title: str | None = None,
    ) -> None:
        self.close()
        self._opening = True
        try:
            self._work_rect = _monitor_work_area_at(anchor_x, anchor_y)
            geom = compute_panel_geometry(entries, header_title=header_title, min_width=MENU_MIN_WIDTH)
            px, py = place_menu_in_work_area(anchor_x, anchor_y, geom.width, geom.height, self._work_rect)
            self._main.show_panel(entries, px, py, geom, header_title=header_title)
            if self._main.hwnd:
                user32.ShowWindow(self._main.hwnd, SW_SHOW)
                user32.SetForegroundWindow(self._main.hwnd)
            self._was_lbutton_down = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        finally:
            self._opening = False

    def poll_dismiss_if_clicked_outside(self) -> None:
        """Close the menu if the user clicks outside both panels (fallback if OS blocks SetForegroundWindow)."""
        if not self._main.visible or self._opening:
            return
        down = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        if down and not self._was_lbutton_down:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            if not self._main.contains_point(pt.x, pt.y) and not self._sub.contains_point(pt.x, pt.y):
                self.close()
        self._was_lbutton_down = down

    def close(self) -> None:
        self._active_sub_parent_idx = None
        self._sub.hide()
        self._main.hide()

    def destroy(self) -> None:
        self._sub.destroy()
        self._main.destroy()

    def _handle_main_hover(self, idx: int | None) -> None:
        if idx is None:
            return
        entry = self._main.entries[idx]
        if entry.submenu is not None:
            if self._active_sub_parent_idx == idx and self._sub.visible:
                return
            self._active_sub_parent_idx = idx
            sub_geom = compute_panel_geometry(entry.submenu, header_title=None, min_width=SUBMENU_MIN_WIDTH)
            row_rect = next((r for r in self._main.geometry.row_rects if r[0] == idx), None)
            row_screen_y = self._main.y + (row_rect[2] if row_rect else SHADOW_PAD)
            sx, sy = place_submenu_in_work_area(
                self._main.x,
                self._main.geometry.width,
                row_screen_y,
                sub_geom.width,
                sub_geom.height,
                self._work_rect,
            )
            self._sub.show_panel(entry.submenu, sx, sy, sub_geom, header_title=None)
        elif self._sub.visible:
            self._active_sub_parent_idx = None
            self._sub.hide()

    def _handle_main_click(self, idx: int) -> None:
        entry = self._main.entries[idx]
        if entry.submenu is not None:
            self._handle_main_hover(idx)
            return
        cmd_id = entry.cmd_id
        self.close()
        if cmd_id:
            self._on_select(cmd_id)

    def _handle_sub_click(self, idx: int) -> None:
        entry = self._sub.entries[idx]
        cmd_id = entry.cmd_id
        self.close()
        if cmd_id:
            self._on_select(cmd_id)

    def _handle_deactivate(self, activating_hwnd: int) -> None:
        if self._opening:
            return
        if self._sub.hwnd and activating_hwnd == int(self._sub.hwnd):
            return
        self.close()
