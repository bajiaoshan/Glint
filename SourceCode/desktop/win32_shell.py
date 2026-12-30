"""Glint V5.1 — Pure-Win32 System Tray Icon, Global Hotkeys & Smart Scene Whitelist.

Zero external packages required (uses native user32, shell32, kernel32 via ctypes):
1. System Tray (`Shell_NotifyIconW`) using Glint's real multi-resolution glint.ico,
   left-click to restore/hide card, right-click native popup menu for instant controls.
2. Global Hotkeys (`RegisterHotKey`):
     - Ctrl+Alt+G : Show / Hide Glint compact card
     - Ctrl+Alt+L : Toggle Global Feathered Edge-Light Halo
     - Ctrl+Alt+R : Start 60-Second Far-Gaze Micro-Break
3. Smart Silent Whitelist (`detect_silent_scene`):
     - Automatically detects online meetings/screen-sharing (Tencent Meeting, Zoom,
       Teams, DingTalk, Feishu, OBS), PPT/WPS slide shows, and borderless/fullscreen
       games (while keeping browsers & video players protected by the eye-care halo).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
from pathlib import Path
from typing import Callable

user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

# Win32 Constants
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_HOTKEY = 0x0312
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020
TPM_RIGHTBUTTON = 0x0002

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2

# Menu & Hotkey IDs
HK_SHOW_HIDE = 101
HK_TOGGLE_LIGHT = 102
HK_START_REST = 103

MENU_SHOW_HIDE = 2001
MENU_TOGGLE_LIGHT = 2002
MENU_START_REST = 2003
MENU_TOGGLE_DND = 2004
MENU_EXIT = 2005

# Smart Silent Scene Whitelist
MEETING_PROCESS_LABELS: dict[str, str] = {
    "wemeetapp.exe": "腾讯会议",
    "wemeet.exe": "腾讯会议",
    "zoom.exe": "Zoom 会议",
    "teams.exe": "Teams 会议",
    "ms-teams.exe": "Teams 会议",
    "dingtalk.exe": "钉钉会议",
    "feishu.exe": "飞书会议",
    "lark.exe": "飞书会议",
    "obs64.exe": "OBS 录屏",
    "obs32.exe": "OBS 录屏",
}

# Browsers / video players / productivity apps should NOT be treated as fullscreen games
VIDEO_AND_WORK_EXCLUSIONS: set[str] = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "bilibili.exe",
    "potplayermini64.exe",
    "potplayermini.exe",
    "vlc.exe",
    "mpv.exe",
    "iexplore.exe",
    "explorer.exe",
    "code.exe",
    "devenv.exe",
    "pycharm64.exe",
    "idea64.exe",
    "python.exe",
    "pythonw.exe",
    "wps.exe",
    "winword.exe",
    "excel.exe",
    "searchhost.exe",
    "shellexperiencehost.exe",
    "lockapp.exe",
    "applicationframehost.exe",
}

SHELL_WINDOW_CLASSES: set[str] = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "Windows.UI.Core.CoreWindow",
    "TkTopLevel",
}

# Win32 ctypes structures & 64-bit-safe prototypes
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.LoadImageW.restype = wintypes.HANDLE
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
user32.UnregisterClassW.restype = wintypes.BOOL
user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyIcon.restype = wintypes.BOOL
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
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


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


def _get_process_exe_name(hwnd: int) -> str:
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def _get_window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    try:
        user32.GetClassNameW(hwnd, buf, 128)
        return buf.value
    except Exception:
        return ""


def detect_silent_scene(self_hwnd: int = 0) -> tuple[bool, str]:
    """Detect whether foreground app is a meeting, PPT slideshow, or fullscreen game."""
    try:
        fg = user32.GetForegroundWindow()
        if not fg or fg == self_hwnd:
            return False, ""
        cls = _get_window_class(fg)
        if cls in SHELL_WINDOW_CLASSES:
            return False, ""

        exe = _get_process_exe_name(fg)
        if not exe:
            return False, ""

        # 1. Online meeting / screen-sharing / recording app in foreground
        if exe in MEETING_PROCESS_LABELS:
            return True, MEETING_PROCESS_LABELS[exe]

        # 2. PowerPoint / WPS slide show presentation mode
        if cls == "screenClass" or (exe == "powerpnt.exe" and "slide" in cls.lower()):
            return True, "PPT 幻灯片放映"

        # 3. Borderless / exclusive fullscreen game (excluding browsers & video players)
        if exe not in VIDEO_AND_WORK_EXCLUSIONS:
            hmon = user32.MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    mr = mi.rcMonitor
                    rc = RECT()
                    style = user32.GetWindowLongW(fg, -16) & 0xFFFFFFFF
                    has_caption = bool(style & 0x00C00000)
                    if (not has_caption) and user32.GetWindowRect(fg, ctypes.byref(rc)):
                        is_fs = (
                            rc.left <= mr.left + 2
                            and rc.top <= mr.top + 2
                            and rc.right >= mr.right - 2
                            and rc.bottom >= mr.bottom - 2
                        )
                        if is_fs:
                            if exe == "wpp.exe":
                                return True, "WPS 演示放映"
                            return True, f"全屏游戏 · {exe.removesuffix('.exe')}"
    except Exception:
        pass
    return False, ""


class Win32TrayAndHotkeyService:
    """Background Win32 message loop hosting Glint's System Tray icon and Global Hotkeys."""

    def __init__(
        self,
        icon_path: Path,
        dispatch_ui: Callable[[Callable[[], None]], None],
        on_toggle_window: Callable[[], None],
        on_toggle_light: Callable[[], None],
        on_start_rest: Callable[[], None],
        on_toggle_dnd: Callable[[], None],
        on_exit: Callable[[], None],
    ) -> None:
        self._icon_path = icon_path
        self._dispatch_ui = dispatch_ui
        self._on_toggle_window = on_toggle_window
        self._on_toggle_light = on_toggle_light
        self._on_start_rest = on_start_rest
        self._on_toggle_dnd = on_toggle_dnd
        self._on_exit = on_exit

        self._thread: threading.Thread | None = None
        self._hwnd: int = 0
        self._hicon = None
        self._wndproc_ref = None
        self._hotkeys_ok: list[str] = []
        self._ready_evt = threading.Event()

    @property
    def registered_hotkeys(self) -> list[str]:
        return list(self._hotkeys_ok)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, name="glint-win32-shell", daemon=True)
        self._thread.start()
        self._ready_evt.wait(timeout=1.5)

    def stop(self) -> None:
        hwnd = self._hwnd
        if hwnd:
            try:
                user32.PostMessageW(hwnd, WM_DESTROY, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _show_tray_menu(self, hwnd: int) -> None:
        hmenu = user32.CreatePopupMenu()
        if not hmenu:
            return
        try:
            user32.AppendMenuW(hmenu, MF_STRING, MENU_SHOW_HIDE, "显示 / 隐藏 Glint   (Ctrl+Alt+G)")
            user32.AppendMenuW(hmenu, MF_STRING, MENU_TOGGLE_LIGHT, "开关全局护眼灯   (Ctrl+Alt+L)")
            user32.AppendMenuW(hmenu, MF_STRING, MENU_START_REST, "开始 60 秒远眺   (Ctrl+Alt+R)")
            user32.AppendMenuW(hmenu, MF_STRING, MENU_TOGGLE_DND, "心流免打扰 30 分钟")
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(hmenu, MF_STRING, MENU_EXIT, "退出 Glint")

            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(hwnd)
            user32.TrackPopupMenu(
                hmenu,
                TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON,
                pt.x,
                pt.y,
                0,
                hwnd,
                None,
            )
            user32.PostMessageW(hwnd, 0, 0, 0)
        finally:
            user32.DestroyMenu(hmenu)

    def _run_loop(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = f"GlintTrayHost_{os.getpid()}"

        def wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_TRAYICON:
                ev = lparam & 0xFFFF
                if ev in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self._dispatch_ui(self._on_toggle_window)
                elif ev == WM_RBUTTONUP:
                    self._show_tray_menu(hwnd)
                return 0
            if msg == WM_COMMAND:
                cmd_id = wparam & 0xFFFF
                if cmd_id == MENU_SHOW_HIDE:
                    self._dispatch_ui(self._on_toggle_window)
                elif cmd_id == MENU_TOGGLE_LIGHT:
                    self._dispatch_ui(self._on_toggle_light)
                elif cmd_id == MENU_START_REST:
                    self._dispatch_ui(self._on_start_rest)
                elif cmd_id == MENU_TOGGLE_DND:
                    self._dispatch_ui(self._on_toggle_dnd)
                elif cmd_id == MENU_EXIT:
                    self._dispatch_ui(self._on_exit)
                return 0
            if msg == WM_HOTKEY:
                if wparam == HK_SHOW_HIDE:
                    self._dispatch_ui(self._on_toggle_window)
                elif wparam == HK_TOGGLE_LIGHT:
                    self._dispatch_ui(self._on_toggle_light)
                elif wparam == HK_START_REST:
                    self._dispatch_ui(self._on_start_rest)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wnd_proc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        user32.RegisterClassW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(0, cls_name, "GlintTrayHost", 0, 0, 0, 0, 0, 0, 0, hinst, None)
        self._hwnd = int(hwnd or 0)
        if not self._hwnd:
            self._ready_evt.set()
            return

        # Load Glint multi-resolution icon into Windows System Tray
        if self._icon_path.exists():
            self._hicon = user32.LoadImageW(None, str(self._icon_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_TIP | (NIF_ICON if self._hicon else 0)
        nid.uCallbackMessage = WM_TRAYICON
        if self._hicon:
            nid.hIcon = self._hicon
        nid.szTip = "Glint · 端侧护眼守护（左键显隐 / 右键菜单）"
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

        # Register system-wide global hotkeys (Ctrl+Alt+G / L / R)
        mods = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
        for hk_id, vk, label in (
            (HK_SHOW_HIDE, ord("G"), "Ctrl+Alt+G"),
            (HK_TOGGLE_LIGHT, ord("L"), "Ctrl+Alt+L"),
            (HK_START_REST, ord("R"), "Ctrl+Alt+R"),
        ):
            if user32.RegisterHotKey(self._hwnd, hk_id, mods, vk):
                self._hotkeys_ok.append(label)

        self._ready_evt.set()

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        # Clean teardown: unregister hotkeys & remove system tray icon
        for hk_id in (HK_SHOW_HIDE, HK_TOGGLE_LIGHT, HK_START_REST):
            user32.UnregisterHotKey(self._hwnd, hk_id)
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        if self._hicon:
            user32.DestroyIcon(self._hicon)
            self._hicon = None
        user32.DestroyWindow(self._hwnd)
        user32.UnregisterClassW(cls_name, hinst)
        self._hwnd = 0
