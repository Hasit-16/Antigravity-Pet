"""Win32 per-pixel alpha layered overlay window, drag support, tray icon, and menus."""

from __future__ import annotations

import ctypes
import math
import time
from ctypes import wintypes

from PIL import Image

from .config import CloverConfig
from .sprites import SpriteSheet, rgba_to_premultiplied_bgra
from .state_machine import CloverStateMachine

# Win32 constants
WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4

HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B
WM_APP = 0x8000
WM_TRAYICON = WM_APP + 1
WM_REMOTE_COMMAND = WM_APP + 2

SPI_GETWORKAREA = 0x0030
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

MF_STRING = 0x00000000
MF_POPUP = 0x00000010
MF_SEPARATOR = 0x00000800
MF_CHECKED = 0x00000008
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
IDI_APPLICATION = 32512

TIMER_TICK_ID = 1
TIMER_INTERVAL_MS = 20  # 50 Hz tick for accurate ms frame durations

# Menu command IDs
CMD_RESUME_AUTO = 1001
CMD_SNAP_IDE = 1002
CMD_TOGGLE_HIDE = 1003
CMD_TOGGLE_TOPMOST = 1004
CMD_QUIT = 1005
CMD_PREVIEW_BASE = 2000
CMD_SIZE_BASE = 3000

SIZE_PRESETS: list[tuple[int, str]] = [
    (96, "Small (96 px)"),
    (128, "Compact (128 px)"),
    (160, "Medium (160 px)"),
    (192, "Native Cell (192 px)"),
]

REMOTE_ACTION_MAP = {
    1: "hide",
    2: "show",
    3: "snap",
    4: "quit",
}
REMOTE_ACTION_TO_CODE = {v: k for k, v in REMOTE_ACTION_MAP.items()}

PREVIEW_MENU_ITEMS: list[tuple[str, str]] = [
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

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
ENUMWINDOWSPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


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


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


def _configure_win32_signatures() -> None:
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL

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

    user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = wintypes.BOOL

    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL

    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT

    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None

    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL

    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t

    user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
    user32.KillTimer.restype = wintypes.BOOL

    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL

    user32.SetCapture.argtypes = [wintypes.HWND]
    user32.SetCapture.restype = wintypes.HWND

    user32.ReleaseCapture.argtypes = []
    user32.ReleaseCapture.restype = wintypes.BOOL

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC

    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int

    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL

    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int

    user32.EnumWindows.argtypes = [ENUMWINDOWSPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL

    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int

    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wintypes.HMENU

    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.DestroyMenu.restype = wintypes.BOOL

    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.AppendMenuW.restype = wintypes.BOOL

    user32.TrackPopupMenuEx.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    user32.TrackPopupMenuEx.restype = wintypes.BOOL

    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadCursorW.restype = wintypes.HCURSOR

    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadIconW.restype = wintypes.HICON

    user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
    user32.CreateIconIndirect.restype = wintypes.HICON

    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.DestroyIcon.restype = wintypes.BOOL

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

    gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
    gdi32.CreateBitmap.restype = wintypes.HBITMAP

    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ

    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL

    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL


_configure_win32_signatures()


def enable_per_monitor_dpi() -> None:
    """Enable PerMonitorV2 DPI awareness so cursor and window coordinates align."""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (DPI_AWARENESS_CONTEXT)-4
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except OSError:
        pass


def _create_tray_icon_from_frame(rgba_bytes: bytes, width: int, height: int) -> tuple[wintypes.HICON, bool]:
    """Create a 32x32 tray HICON from Clover's idle sprite; returns (hicon, owns_handle)."""
    try:
        img = Image.frombytes("RGBA", (width, height), rgba_bytes)
        icon_img = img.resize((32, 32), Image.Resampling.LANCZOS)
        bgra = rgba_to_premultiplied_bgra(icon_img.tobytes("raw", "RGBA"))

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = 32
        bmi.bmiHeader.biHeight = -32
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        bits_ptr = ctypes.c_void_p()
        screen_dc = user32.GetDC(None)
        hbm_color = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0)
        user32.ReleaseDC(None, screen_dc)
        if not hbm_color or not bits_ptr.value:
            raise RuntimeError("CreateDIBSection failed")
        ctypes.memmove(bits_ptr, bgra, len(bgra))

        hbm_mask = gdi32.CreateBitmap(32, 32, 1, 1, None)
        ii = ICONINFO(fIcon=True, xHotspot=0, yHotspot=0, hbmMask=hbm_mask, hbmColor=hbm_color)
        hicon = user32.CreateIconIndirect(ctypes.byref(ii))
        gdi32.DeleteObject(hbm_color)
        if hbm_mask:
            gdi32.DeleteObject(hbm_mask)
        if hicon:
            return hicon, True
    except Exception:
        pass

    fallback = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
    return fallback, False


def find_antigravity_window_rect(ignore_hwnd: int = 0) -> tuple[int, int, int, int] | None:
    """Locate a visible, unminimized Antigravity window rect `(left, top, right, bottom)`."""
    found: list[tuple[int, int, int, int]] = []
    buf = ctypes.create_unicode_buffer(256)

    def _callback(hwnd: wintypes.HWND, _lparam: wintypes.LPARAM) -> wintypes.BOOL:
        if hwnd == ignore_hwnd:
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        length = user32.GetWindowTextW(hwnd, buf, 256)
        if length <= 0:
            return True
        title = buf.value
        if "Antigravity" in title and "Clover" not in title:
            rect = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                if (rect.right - rect.left) >= 300 and (rect.bottom - rect.top) >= 200:
                    found.append((rect.left, rect.top, rect.right, rect.bottom))
                    return False
        return True

    proc = ENUMWINDOWSPROC(_callback)
    user32.EnumWindows(proc, 0)
    return found[0] if found else None


def get_primary_work_area() -> tuple[int, int, int, int]:
    """Return primary monitor work area `(left, top, right, bottom)`."""
    rect = RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return (rect.left, rect.top, rect.right, rect.bottom)


def clamp_to_virtual_screen(x: int, y: int, width: int, height: int) -> tuple[int, int]:
    """Clamp window coordinates so Clover stays reachable on the virtual desktop."""
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if vw <= 0 or vh <= 0:
        return (x, y)
    clamped_x = max(vx, min(x, vx + vw - width))
    clamped_y = max(vy, min(y, vy + vh - height))
    return (clamped_x, clamped_y)


class CloverOverlayWindow:
    """Transparent Win32 layered window rendering Clover with drag, tray, and test menu."""

    def __init__(
        self,
        sprites: SpriteSheet,
        state_machine: CloverStateMachine,
        config: CloverConfig,
    ) -> None:
        self._sprites = sprites
        self._state = state_machine
        self._config = config
        self._w = sprites.frame_width
        self._h = sprites.frame_height
        self.hwnd: wintypes.HWND | None = None

        self._screen_dc: wintypes.HDC | None = None
        self._mem_dc: wintypes.HDC | None = None
        self._hbmp: wintypes.HBITMAP | None = None
        self._old_bmp: wintypes.HGDIOBJ | None = None
        self._bits_ptr = ctypes.c_void_p()

        self._hicon: wintypes.HICON | None = None
        self._owns_icon = False
        self._tray_added = False

        self._x = 0
        self._y = 0
        self._dragging = False
        self._drag_moved = False
        self._drag_start_cursor = (0, 0)
        self._drag_start_win = (0, 0)
        self._prev_cursor_x = 0
        self._last_rendered_key: tuple[str, int] | None = None
        self._wndproc_ref: WNDPROC | None = None

    def create(self) -> None:
        """Create layered window, backing DIB buffer, tray icon, and timer."""
        enable_per_monitor_dpi()
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = "CloverPetOverlayClass"
        self._wndproc_ref = WNDPROC(self._wnd_proc)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinstance
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))  # IDC_ARROW
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        self._determine_initial_position()

        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if self._config.always_on_top:
            ex_style |= WS_EX_TOPMOST

        self.hwnd = user32.CreateWindowExW(
            ex_style,
            class_name,
            "Clover Pet",
            WS_POPUP,
            self._x,
            self._y,
            self._w,
            self._h,
            None,
            None,
            hinstance,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())

        self._init_gdi_buffer()
        self._add_tray_icon()
        self._render_tick(force=True)

        if not self._config.hidden:
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

        user32.SetTimer(self.hwnd, TIMER_TICK_ID, TIMER_INTERVAL_MS, None)

    def run_loop(self) -> None:
        """Run the Win32 message loop until quit."""
        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def post_remote_command(self, action: str) -> None:
        """Marshal an HTTP command safely onto the Win32 UI thread."""
        if not self.hwnd:
            return
        code = REMOTE_ACTION_TO_CODE.get(action)
        if code is not None:
            user32.PostMessageW(self.hwnd, WM_REMOTE_COMMAND, code, 0)

    def _determine_initial_position(self) -> None:
        if self._config.x is not None and self._config.y is not None:
            self._x, self._y = clamp_to_virtual_screen(self._config.x, self._config.y, self._w, self._h)
            return
        self._x, self._y = self._compute_snap_position()

    def _compute_snap_position(self) -> tuple[int, int]:
        ignore = int(self.hwnd) if self.hwnd else 0
        rect = find_antigravity_window_rect(ignore_hwnd=ignore)
        if rect is None:
            rect = get_primary_work_area()
        _, _, right, bottom = rect
        target_x = right - self._w - 28
        target_y = bottom - self._h - 52
        return clamp_to_virtual_screen(target_x, target_y, self._w, self._h)

    def _init_gdi_buffer(self) -> None:
        self._screen_dc = user32.GetDC(None)
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self._w
        bmi.bmiHeader.biHeight = -self._h  # Top-down DIB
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
        if not self._hbmp or not self._bits_ptr.value:
            raise RuntimeError("Failed to create 32-bit DIB section for Clover")
        self._old_bmp = gdi32.SelectObject(self._mem_dc, self._hbmp)

    def _add_tray_icon(self) -> None:
        idle_frame = self._sprites.get_frame("idle", 0)
        self._hicon, self._owns_icon = _create_tray_icon_from_frame(
            idle_frame.rgba,
            idle_frame.width,
            idle_frame.height,
        )
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = "Clover — Antigravity Companion"
        self._tray_added = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))

    def _remove_tray_icon(self) -> None:
        if not self._tray_added or not self.hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        self._tray_added = False

    def _cleanup_gdi(self) -> None:
        if self.hwnd:
            user32.KillTimer(self.hwnd, TIMER_TICK_ID)
        self._remove_tray_icon()
        if self._owns_icon and self._hicon:
            user32.DestroyIcon(self._hicon)
            self._hicon = None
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

    def _render_tick(self, force: bool = False) -> None:
        if not self.hwnd or not self._bits_ptr.value:
            return
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        center_x = self._x + (self._w / 2.0)
        center_y = self._y + (self._h / 2.0)
        decision = self._state.step(pt.x - center_x, pt.y - center_y, now=time.monotonic())
        key = (decision.animation_name, decision.frame_index)

        if force or key != self._last_rendered_key:
            frame = self._sprites.get_frame(decision.animation_name, decision.frame_index)
            ctypes.memmove(self._bits_ptr, frame.premultiplied_bgra, len(frame.premultiplied_bgra))
            self._last_rendered_key = key
            self._push_layered_surface()

    def _push_layered_surface(self) -> None:
        pt_dst = POINT(self._x, self._y)
        sz = SIZE(self._w, self._h)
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

    def _recreate_gdi_buffer(self) -> None:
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
        self._bits_ptr = ctypes.c_void_p()
        self._init_gdi_buffer()

    def _apply_size(self, new_width: int) -> None:
        new_height = round(new_width * 208 / 192)
        if new_width == self._w and new_height == self._h:
            return
        sprite_path = self._config.resolved_sprite_path()
        self._sprites = SpriteSheet.load(
            sprite_path,
            target_width=new_width,
            target_height=new_height,
        )
        old_w, old_h = self._w, self._h
        self._w, self._h = new_width, new_height
        # Keep Clover anchored near its current bottom-center when resizing.
        center_x = self._x + old_w // 2
        bottom_y = self._y + old_h
        self._x, self._y = clamp_to_virtual_screen(
            center_x - new_width // 2,
            bottom_y - new_height,
            new_width,
            new_height,
        )
        self._config.frame_width = new_width
        self._config.frame_height = new_height
        self._config.x = self._x
        self._config.y = self._y
        self._config.save()

        if (
            self._config.close_enter_px is None
            and self._config.close_exit_px is None
            and self._config.far_enter_px is None
            and self._config.far_exit_px is None
        ):
            self._state.set_look_radii(
                round(new_width * 0.33, 1),
                round(new_width * 0.42, 1),
                round(new_width * 2.5, 1),
                round(new_width * 2.8, 1),
            )

        self._recreate_gdi_buffer()
        self._last_rendered_key = None
        self._render_tick(force=True)

    def _show_context_menu(self) -> None:
        if not self.hwnd:
            return
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))

        menu = user32.CreatePopupMenu()
        test_submenu = user32.CreatePopupMenu()
        size_submenu = user32.CreatePopupMenu()

        for idx, (_key, label) in enumerate(PREVIEW_MENU_ITEMS):
            user32.AppendMenuW(test_submenu, MF_STRING, CMD_PREVIEW_BASE + idx, label)
        user32.AppendMenuW(test_submenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(test_submenu, MF_STRING, CMD_RESUME_AUTO, "Resume Live Mode")

        for idx, (preset_w, label) in enumerate(SIZE_PRESETS):
            flags = MF_STRING | (MF_CHECKED if self._w == preset_w else 0)
            user32.AppendMenuW(size_submenu, flags, CMD_SIZE_BASE + idx, label)

        user32.AppendMenuW(menu, MF_POPUP, test_submenu, "Test animations")
        user32.AppendMenuW(menu, MF_POPUP, size_submenu, "Size")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_SNAP_IDE, "Snap near Antigravity")
        hide_label = "Show Clover" if self._config.hidden else "Hide Clover"
        user32.AppendMenuW(menu, MF_STRING, CMD_TOGGLE_HIDE, hide_label)
        topmost_flags = MF_STRING | (MF_CHECKED if self._config.always_on_top else 0)
        user32.AppendMenuW(menu, topmost_flags, CMD_TOGGLE_TOPMOST, "Always on top")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_QUIT, "Quit")

        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenuEx(
            menu,
            TPM_RIGHTBUTTON | TPM_RETURNCMD,
            pt.x,
            pt.y,
            self.hwnd,
            None,
        )
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)  # Also destroys attached submenus

        if cmd:
            self._handle_menu_command(int(cmd))

    def _handle_menu_command(self, cmd_id: int) -> None:
        if CMD_PREVIEW_BASE <= cmd_id < CMD_PREVIEW_BASE + len(PREVIEW_MENU_ITEMS):
            anim_key, _ = PREVIEW_MENU_ITEMS[cmd_id - CMD_PREVIEW_BASE]
            if self._config.hidden:
                self._set_hidden(False)
            self._state.trigger_preview(anim_key)
            self._render_tick(force=True)
            return

        if CMD_SIZE_BASE <= cmd_id < CMD_SIZE_BASE + len(SIZE_PRESETS):
            preset_w, _ = SIZE_PRESETS[cmd_id - CMD_SIZE_BASE]
            self._apply_size(preset_w)
            return

        if cmd_id == CMD_RESUME_AUTO:
            self._state.trigger_preview("auto")
            self._render_tick(force=True)
        elif cmd_id == CMD_SNAP_IDE:
            if self._config.hidden:
                self._set_hidden(False)
            self._x, self._y = self._compute_snap_position()
            self._config.x, self._config.y = self._x, self._y
            self._config.save()
            self._push_layered_surface()
        elif cmd_id == CMD_TOGGLE_HIDE:
            self._set_hidden(not self._config.hidden)
        elif cmd_id == CMD_TOGGLE_TOPMOST:
            self._set_always_on_top(not self._config.always_on_top)
        elif cmd_id == CMD_QUIT:
            if self.hwnd:
                user32.DestroyWindow(self.hwnd)

    def _set_hidden(self, hidden: bool) -> None:
        self._config.hidden = hidden
        self._config.save()
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_HIDE if hidden else SW_SHOWNOACTIVATE)

    def _set_always_on_top(self, topmost: bool) -> None:
        self._config.always_on_top = topmost
        self._config.save()
        if self.hwnd:
            insert_after = HWND_TOPMOST if topmost else HWND_NOTOPMOST
            user32.SetWindowPos(
                self.hwnd,
                wintypes.HWND(insert_after),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )

    def _wnd_proc(
        self,
        hwnd: wintypes.HWND,
        msg: wintypes.UINT,
        wparam: wintypes.WPARAM,
        lparam: wintypes.LPARAM,
    ) -> LRESULT:
        if msg == WM_TIMER and wparam == TIMER_TICK_ID:
            if not self._config.hidden:
                self._render_tick()
            return 0

        if msg == WM_LBUTTONDOWN:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self._dragging = True
            self._drag_moved = False
            self._drag_start_cursor = (pt.x, pt.y)
            self._drag_start_win = (self._x, self._y)
            self._prev_cursor_x = pt.x
            user32.SetCapture(hwnd)
            return 0

        if msg == WM_MOUSEMOVE and self._dragging:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            total_dx = pt.x - self._drag_start_cursor[0]
            total_dy = pt.y - self._drag_start_cursor[1]
            if not self._drag_moved and math.hypot(total_dx, total_dy) >= 4.0:
                self._drag_moved = True
            if self._drag_moved:
                step_dx = pt.x - self._prev_cursor_x
                self._state.set_dragging(True, dx=float(step_dx))
                nx, ny = clamp_to_virtual_screen(
                    self._drag_start_win[0] + total_dx,
                    self._drag_start_win[1] + total_dy,
                    self._w,
                    self._h,
                )
                self._x, self._y = nx, ny
                self._render_tick(force=True)
            self._prev_cursor_x = pt.x
            return 0

        if msg == WM_LBUTTONUP and self._dragging:
            self._dragging = False
            user32.ReleaseCapture()
            self._state.set_dragging(False)
            if self._drag_moved:
                self._config.x = self._x
                self._config.y = self._y
                self._config.save()
            else:
                self._state.dismiss_transient()
            self._render_tick(force=True)
            return 0

        if msg in (WM_RBUTTONUP, WM_CONTEXTMENU):
            self._show_context_menu()
            return 0

        if msg == WM_TRAYICON:
            sub_msg = int(lparam) & 0xFFFF
            if sub_msg in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._show_context_menu()
            elif sub_msg in (WM_LBUTTONDBLCLK, WM_LBUTTONUP):
                self._set_hidden(not self._config.hidden)
            return 0

        if msg == WM_REMOTE_COMMAND:
            action = REMOTE_ACTION_MAP.get(int(wparam), "")
            if action == "hide":
                self._set_hidden(True)
            elif action == "show":
                self._set_hidden(False)
            elif action == "snap":
                self._handle_menu_command(CMD_SNAP_IDE)
            elif action == "quit":
                user32.DestroyWindow(hwnd)
            return 0

        if msg == WM_COMMAND:
            self._handle_menu_command(int(wparam) & 0xFFFF)
            return 0

        if msg == WM_DESTROY:
            self._cleanup_gdi()
            user32.PostQuitMessage(0)
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
