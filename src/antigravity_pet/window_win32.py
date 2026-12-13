"""Win32 per-pixel alpha layered overlay window, hover tooltip, tray icon, and V2 controls."""

from __future__ import annotations

import ctypes
import json
import math
import subprocess
import time
import webbrowser
from ctypes import wintypes

from PIL import Image, ImageDraw, ImageFont

from .chimes import play_chime
from .config import PetConfig
from .context_menu import DarkContextMenu, MenuEntry
from .pets import PetLibrary
from .sprites import SpriteSheet, rgba_to_premultiplied_bgra
from .state_machine import PetStateMachine

# Win32 constants
CS_DBLCLKS = 0x0008
WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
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
WM_MOUSEWHEEL = 0x020A
WM_CONTEXTMENU = 0x007B
WM_APP = 0x8000
WM_TRAYICON = WM_APP + 1
WM_REMOTE_COMMAND = WM_APP + 2

MK_CONTROL = 0x0008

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
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
IDI_APPLICATION = 32512

TIMER_TICK_ID = 1
TIMER_INTERVAL_MS = 20  # 50 Hz tick for accurate ms frame durations
TIMER_RESIZE_ID = 2
RESIZE_DEBOUNCE_MS = 65

# Menu command IDs
CMD_OPEN_MANAGER = 1000
CMD_RESUME_AUTO = 1001
CMD_SNAP_IDE = 1002
CMD_TOGGLE_HIDE = 1003
CMD_TOGGLE_TOPMOST = 1004
CMD_QUIT = 1005
CMD_TOGGLE_ANTIGRAVITY_ONLY = 1007
CMD_TOGGLE_CHIMES = 1008
CMD_UPDATE_RESTART = 1009
CMD_PREVIEW_BASE = 2000
CMD_SIZE_BASE = 3000

SIZE_PRESETS: list[tuple[int, str]] = [
    (96, "Small (96 px)"),
    (128, "Compact (128 px)"),
    (160, "Medium (160 px)"),
    (192, "Native (192 px)"),
    (240, "Large (240 px)"),
]

REMOTE_ACTION_MAP = {
    1: "hide",
    2: "show",
    3: "snap",
    4: "quit",
    5: "reload_config",
    6: "open_manager",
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

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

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
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except OSError:
        pass


def open_pet_manager(port: int) -> None:
    """Open the standalone Pet Manager UI in app mode (Edge/Chrome) or default browser."""
    url = f"http://127.0.0.1:{port}/ui"
    try:
        import winreg

        for exe_name in ("msedge.exe", "chrome.exe"):
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(
                        root,
                        rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}",
                    ) as key:
                        exe_path, _ = winreg.QueryValueEx(key, None)
                        if exe_path:
                            subprocess.Popen([exe_path, f"--app={url}"])  # noqa: S603
                            return
                except OSError:
                    continue
    except OSError:
        pass
    webbrowser.open(url)


def _create_tray_icon_from_frame(rgba_bytes: bytes, width: int, height: int) -> tuple[wintypes.HICON, bool]:
    """Create a 32x32 tray HICON from the active pet's idle sprite; returns (hicon, owns_handle)."""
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
        if "Antigravity" in title and "Antigravity Pet" not in title:
            rect = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                if (rect.right - rect.left) >= 300 and (rect.bottom - rect.top) >= 200:
                    found.append((rect.left, rect.top, rect.right, rect.bottom))
                    return False
        return True

    proc = ENUMWINDOWSPROC(_callback)
    user32.EnumWindows(proc, 0)
    return found[0] if found else None


def is_antigravity_foreground(own_hwnd: int = 0) -> bool:
    """Return True if Antigravity or Antigravity Pet itself is currently the active foreground window."""
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    if own_hwnd and int(fg) == int(own_hwnd):
        return True
    buf = ctypes.create_unicode_buffer(256)
    length = user32.GetWindowTextW(fg, buf, 256)
    if length <= 0:
        return False
    return "Antigravity" in buf.value


def get_primary_work_area() -> tuple[int, int, int, int]:
    """Return primary monitor work area `(left, top, right, bottom)`."""
    rect = RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return (rect.left, rect.top, rect.right, rect.bottom)


def clamp_to_virtual_screen(x: int, y: int, width: int, height: int) -> tuple[int, int]:
    """Clamp window coordinates so Antigravity Pet stays reachable on the virtual desktop."""
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if vw <= 0 or vh <= 0:
        return (x, y)
    clamped_x = max(vx, min(x, vx + vw - width))
    clamped_y = max(vy, min(y, vy + vh - height))
    return (clamped_x, clamped_y)


class StatusTooltipWindow:
    """Sleek dark layered pill rendered above the pet while hovered."""

    def __init__(self, hinstance: wintypes.HINSTANCE) -> None:
        self._hinstance = hinstance
        self._hwnd: wintypes.HWND | None = None
        self._wndproc_ref: WNDPROC | None = None
        self._screen_dc: wintypes.HDC | None = None
        self._mem_dc: wintypes.HDC | None = None
        self._hbmp: wintypes.HBITMAP | None = None
        self._old_bmp: wintypes.HGDIOBJ | None = None
        self._bits_ptr = ctypes.c_void_p()
        self._visible = False
        self._last_text = ""
        self._w = 0
        self._h = 0
        try:
            self._font = ImageFont.truetype("segoeui.ttf", 12)
        except OSError:
            self._font = ImageFont.load_default()

    def create(self) -> None:
        class_name = "AntigravityPetTooltipClass"
        self._wndproc_ref = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = self._hinstance
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))
        self._hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
            class_name,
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
        self._screen_dc = user32.GetDC(None)
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)

    def show_above(self, text: str, pet_x: int, pet_y: int, pet_w: int) -> None:
        if not self._hwnd:
            return
        if text != self._last_text or self._hbmp is None:
            self._render_pill_bitmap(text)
            self._last_text = text

        x, y = clamp_to_virtual_screen(pet_x + (pet_w - self._w) // 2, pet_y - self._h - 6, self._w, self._h)
        pt_dst = POINT(x, y)
        sz = SIZE(self._w, self._h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self._hwnd,
            self._screen_dc,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            self._mem_dc,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        if not self._visible:
            user32.ShowWindow(self._hwnd, SW_SHOWNOACTIVATE)
            self._visible = True

    def hide(self) -> None:
        if self._hwnd and self._visible:
            user32.ShowWindow(self._hwnd, SW_HIDE)
            self._visible = False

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
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None

    def _render_pill_bitmap(self, text: str) -> None:
        dummy = Image.new("RGBA", (1, 1))
        d = ImageDraw.Draw(dummy)
        bbox = d.textbbox((0, 0), text, font=self._font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        self._w = max(48, tw + 20)
        self._h = max(24, th + 12)

        img = Image.new("RGBA", (self._w, self._h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            (0, 0, self._w - 1, self._h - 1),
            radius=10,
            fill=(20, 23, 32, 235),
            outline=(56, 65, 92, 240),
            width=1,
        )
        draw.text((10 - bbox[0], 6 - bbox[1]), text, font=self._font, fill=(238, 241, 247, 255))

        bgra = rgba_to_premultiplied_bgra(img.tobytes("raw", "RGBA"))
        if self._mem_dc and self._old_bmp:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
            self._old_bmp = None
        if self._hbmp:
            gdi32.DeleteObject(self._hbmp)
            self._hbmp = None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self._w
        bmi.bmiHeader.biHeight = -self._h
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


class PetOverlayWindow:
    """Transparent Win32 layered window rendering Antigravity Pet with drag, tray, tooltip, and V2 controls."""

    def __init__(
        self,
        sprites: SpriteSheet,
        state_machine: PetStateMachine,
        config: PetConfig,
        pet_library: PetLibrary | None = None,
    ) -> None:
        self._sprites = sprites
        self._state = state_machine
        self._config = config
        self._pets = pet_library or PetLibrary()
        self._w = sprites.frame_width
        self._h = sprites.frame_height
        self.hwnd: wintypes.HWND | None = None

        self._screen_dc: wintypes.HDC | None = None
        self._mem_dc: wintypes.HDC | None = None
        self._hbmp: wintypes.HBITMAP | None = None
        self._old_bmp: wintypes.HGDIOBJ | None = None
        self._bits_ptr = ctypes.c_void_p()

        self._tooltip: StatusTooltipWindow | None = None
        self._context_menu: DarkContextMenu | None = None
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
        self._tick_count = 0
        self._auto_hidden_for_focus = False
        self._dbl_alt_toggle = False
        self._pending_wheel_width: int | None = None
        self._update_available = False
        self._loaded_sprite_key: tuple[str, int, str] = (
            config.active_pet_id,
            sprites.frame_width,
            json.dumps(config.timing_overrides, sort_keys=True),
        )

    def create(self) -> None:
        """Create layered window, backing DIB buffer, tooltip, tray icon, and timer."""
        enable_per_monitor_dpi()
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = "AntigravityPetOverlayClass"
        self._wndproc_ref = WNDPROC(self._wnd_proc)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_DBLCLKS
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinstance
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        self._determine_initial_position()

        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if self._config.always_on_top:
            ex_style |= WS_EX_TOPMOST

        self.hwnd = user32.CreateWindowExW(
            ex_style,
            class_name,
            "Antigravity Pet",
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
        self._tooltip = StatusTooltipWindow(hinstance)
        self._tooltip.create()
        self._context_menu = DarkContextMenu(hinstance, on_select=self._handle_menu_command)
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
        bmi.bmiHeader.biHeight = -self._h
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
            raise RuntimeError("Failed to create 32-bit DIB section for Antigravity Pet")
        self._old_bmp = gdi32.SelectObject(self._mem_dc, self._hbmp)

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

    def _reload_from_config(self) -> None:
        """Apply updated settings immediately; only re-slice sprites if pet, size, or timings changed."""
        new_w = max(64, min(288, int(self._config.frame_width)))
        timing_key = json.dumps(self._config.timing_overrides, sort_keys=True)
        new_sprite_key = (self._config.active_pet_id, new_w, timing_key)

        if new_sprite_key != self._loaded_sprite_key:
            profile = self._pets.get_pet(self._config.active_pet_id)
            new_h = round(new_w * profile.cell_aspect)
            self._config.frame_width = new_w
            self._config.frame_height = new_h

            self._sprites = SpriteSheet.load_profile(
                profile,
                target_width=new_w,
                target_height=new_h,
                edge_smoothing=True,
                timing_overrides=self._config.timing_overrides,
            )
            self._state.set_animation_specs(self._sprites.specs)
            self._loaded_sprite_key = new_sprite_key

            if new_w != self._w or new_h != self._h:
                old_w, old_h = self._w, self._h
                self._w, self._h = new_w, new_h
                center_x = self._x + old_w // 2
                bottom_y = self._y + old_h
                self._x, self._y = clamp_to_virtual_screen(
                    center_x - new_w // 2,
                    bottom_y - new_h,
                    new_w,
                    new_h,
                )
                self._recreate_gdi_buffer()

            self._last_rendered_key = None

        self._state.set_look_radii(*self._config.resolved_look_radii())
        self._set_always_on_top(self._config.always_on_top, persist=False)
        self._sync_visibility_and_follow()
        self._render_tick(force=True)

    def _apply_size(self, new_width: int) -> None:
        new_width = max(64, min(288, int(new_width)))
        if new_width == self._w:
            return
        self._config.frame_width = new_width
        self._reload_from_config()
        self._config.x = self._x
        self._config.y = self._y
        self._config.save()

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
        nid.szTip = "Antigravity Pet"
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
        if self._tooltip:
            self._tooltip.destroy()
            self._tooltip = None
        if self._context_menu:
            self._context_menu.destroy()
            self._context_menu = None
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

    def _sync_visibility_and_follow(self) -> None:
        if not self.hwnd or self._config.hidden:
            if self._tooltip:
                self._tooltip.hide()
            return

        if self._config.visibility_mode == "antigravity_only":
            if self._context_menu and self._context_menu.is_open:
                return
            ag_active = is_antigravity_foreground(own_hwnd=int(self.hwnd))
            if not ag_active and not self._auto_hidden_for_focus:
                self._auto_hidden_for_focus = True
                user32.ShowWindow(self.hwnd, SW_HIDE)
                if self._tooltip:
                    self._tooltip.hide()
                return
            if ag_active and self._auto_hidden_for_focus:
                self._auto_hidden_for_focus = False
                user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        elif self._auto_hidden_for_focus:
            self._auto_hidden_for_focus = False
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def _render_tick(self, force: bool = False) -> None:
        if not self.hwnd or not self._bits_ptr.value:
            return
        self._tick_count += 1
        if self._context_menu:
            self._context_menu.poll_dismiss_if_clicked_outside()
        self._sync_visibility_and_follow()

        chime = self._state.consume_chime_event()
        if chime and self._config.sound_enabled:
            play_chime(chime)

        if self._config.hidden or self._auto_hidden_for_focus:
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

        if self._tooltip:
            hovering = (
                self._config.tooltip_enabled
                and not self._dragging
                and self._x <= pt.x <= self._x + self._w
                and self._y <= pt.y <= self._y + self._h
            )
            if hovering:
                self._tooltip.show_above(self._state.status_label(), self._x, self._y, self._w)
            else:
                self._tooltip.hide()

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

    def _show_context_menu(self) -> None:
        if not self.hwnd or not self._context_menu:
            return
        if self._tooltip:
            self._tooltip.hide()
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))

        test_entries = [
            MenuEntry(cmd_id=CMD_PREVIEW_BASE + idx, label=label)
            for idx, (_key, label) in enumerate(PREVIEW_MENU_ITEMS)
        ]
        test_entries.append(MenuEntry(is_divider=True))
        test_entries.append(MenuEntry(cmd_id=CMD_RESUME_AUTO, label="Resume Live Mode"))

        size_entries: list[MenuEntry] = []
        matched_preset = False
        for idx, (preset_w, label) in enumerate(SIZE_PRESETS):
            is_match = self._w == preset_w
            if is_match:
                matched_preset = True
            size_entries.append(
                MenuEntry(cmd_id=CMD_SIZE_BASE + idx, label=label, radio_checked=is_match)
            )
        if not matched_preset:
            size_entries.append(MenuEntry(cmd_id=0, label=f"Custom ({self._w} px)", radio_checked=True))

        profile = self._pets.get_pet(self._config.active_pet_id)
        header_title = f"{profile.name} \u00b7 {self._state.status_label()}"
        hide_label = "Show Pet" if self._config.hidden else "Hide Pet"

        entries = [
            MenuEntry(cmd_id=CMD_OPEN_MANAGER, label="Pet Manager..."),
            MenuEntry(is_divider=True),
            MenuEntry(label="Test animations", submenu=tuple(test_entries)),
            MenuEntry(label="Size", submenu=tuple(size_entries)),
            MenuEntry(is_divider=True),
            MenuEntry(cmd_id=CMD_SNAP_IDE, label="Snap near Corner"),
            MenuEntry(
                cmd_id=CMD_TOGGLE_ANTIGRAVITY_ONLY,
                label="Only when Antigravity active",
                toggle=(self._config.visibility_mode == "antigravity_only"),
            ),
            MenuEntry(
                cmd_id=CMD_TOGGLE_TOPMOST,
                label="Always on top",
                toggle=self._config.always_on_top,
            ),
            MenuEntry(
                cmd_id=CMD_TOGGLE_CHIMES,
                label="Notification chimes",
                toggle=self._config.sound_enabled,
            ),
            MenuEntry(is_divider=True),
            MenuEntry(cmd_id=CMD_TOGGLE_HIDE, label=hide_label),
        ]
        if self._update_available:
            entries.append(MenuEntry(cmd_id=CMD_UPDATE_RESTART, label="Update & Restart"))
        entries.append(MenuEntry(cmd_id=CMD_QUIT, label="Quit", danger=True))
        self._context_menu.open_at(pt.x, pt.y, tuple(entries), header_title=header_title)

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

        if cmd_id == CMD_OPEN_MANAGER:
            open_pet_manager(self._config.port)
        elif cmd_id == CMD_RESUME_AUTO:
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
        elif cmd_id == CMD_TOGGLE_ANTIGRAVITY_ONLY:
            self._config.visibility_mode = (
                "always" if self._config.visibility_mode == "antigravity_only" else "antigravity_only"
            )
            self._config.save()
            self._sync_visibility_and_follow()
        elif cmd_id == CMD_TOGGLE_CHIMES:
            self._config.sound_enabled = not self._config.sound_enabled
            self._config.save()
        elif cmd_id == CMD_UPDATE_RESTART:
            import threading
            from .updater import launch_restarted_pet, pull_updates

            def _do_update() -> None:
                res = pull_updates(timeout_s=8.0)
                if res.get("ok"):
                    launch_restarted_pet(delay_s=0.6)
                    self.post_remote_command("quit")

            threading.Thread(target=_do_update, daemon=True).start()
        elif cmd_id == CMD_QUIT:
            if self.hwnd:
                user32.DestroyWindow(self.hwnd)

    def _set_hidden(self, hidden: bool) -> None:
        self._config.hidden = hidden
        self._config.save()
        if hidden and self._tooltip:
            self._tooltip.hide()
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_HIDE if hidden else SW_SHOWNOACTIVATE)

    def _set_always_on_top(self, topmost: bool, persist: bool = True) -> None:
        self._config.always_on_top = topmost
        if persist:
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

    def _trigger_double_click_action(self) -> None:
        action = self._config.double_click_action
        if action == "alternate":
            self._dbl_alt_toggle = not self._dbl_alt_toggle
            mode = "jump" if self._dbl_alt_toggle else "wave"
        elif action == "jump":
            mode = "jump"
        else:
            mode = "wave"
        self._state.trigger_preview(mode)
        self._render_tick(force=True)

    def _wnd_proc(
        self,
        hwnd: wintypes.HWND,
        msg: wintypes.UINT,
        wparam: wintypes.WPARAM,
        lparam: wintypes.LPARAM,
    ) -> LRESULT:
        if msg == WM_TIMER and wparam == TIMER_TICK_ID:
            self._render_tick()
            return 0

        if msg == WM_TIMER and wparam == TIMER_RESIZE_ID:
            user32.KillTimer(hwnd, TIMER_RESIZE_ID)
            if self._pending_wheel_width is not None:
                target_w = self._pending_wheel_width
                self._pending_wheel_width = None
                self._apply_size(target_w)
            return 0

        if msg == WM_LBUTTONDBLCLK:
            if self._context_menu and self._context_menu.is_open:
                self._context_menu.close()
            self._dragging = False
            user32.ReleaseCapture()
            self._trigger_double_click_action()
            return 0

        if msg == WM_LBUTTONDOWN:
            if self._context_menu and self._context_menu.is_open:
                self._context_menu.close()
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

        if msg == WM_MOUSEWHEEL:
            fw_keys = int(wparam) & 0xFFFF
            if fw_keys & MK_CONTROL:
                delta = ctypes.c_short((int(wparam) >> 16) & 0xFFFF).value
                step = 12 if delta > 0 else -12
                base_w = self._pending_wheel_width if self._pending_wheel_width is not None else self._w
                self._pending_wheel_width = max(64, min(288, base_w + step))
                user32.SetTimer(hwnd, TIMER_RESIZE_ID, RESIZE_DEBOUNCE_MS, None)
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
            elif action == "reload_config":
                self._reload_from_config()
            elif action == "open_manager":
                open_pet_manager(self._config.port)
            elif action == "update_available":
                self._update_available = True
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
