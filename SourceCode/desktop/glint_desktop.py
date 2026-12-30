"""Glint V7.1 — HCI-Scaled Single-Card Unified Smoked Frosted-Glass Desktop App.

All views (Home, Halo, Trend, Calib, System) render inside ONE floating 32-bit RGBA
UpdateLayeredWindow smoked frosted-glass card scaled ergonomically to active display
height (ISO 9241-303 + Fitts's Law), paired with a matching smoked frosted-glass
60-second far-gaze countdown and a flush right-edge vertical frosted-glass rest blade.
"""

from __future__ import annotations

import colorsys
import csv
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import time
import tkinter as tk
from tkinter import colorchooser
from typing import Any

import numpy as np

# Enable crisp HiDPI rendering & distinct Windows taskbar AppID
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Glint.EyeCare.Desktop.71")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
ICON_PATH = ROOT / "SourceCode" / "desktop" / "assets" / "glint.ico"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from SourceCode.backend import database as db
from SourceCode.desktop.edge_overlay import (
    AC_SRC_ALPHA,
    AC_SRC_OVER,
    BI_RGB,
    BITMAPINFO,
    BITMAPINFOHEADER,
    BLENDFUNCTION,
    DIB_RGB_COLORS,
    GlobalEdgeLightOverlay,
    GlobalNudgePill,
    POINT,
    RestCountdownDialog,
    SIZE,
    ULW_ALPHA,
    apply_win11_glass_frame,
    get_active_monitor_bounds,
    gdi32,
    user32,
)
from SourceCode.desktop.inference_numpy import HIGH_FATIGUE_THRESHOLD, desktop_engine
from SourceCode.desktop.prism_card_renderer import (
    DEFAULT_GLASS_THEME,
    GLASS_THEMES,
    UnifiedCardState,
    compute_ergonomic_scale,
    get_card_metrics,
    render_unified_card_bgra,
)
from SourceCode.desktop.sound_chime import ensure_chime_wav, play_rest_complete_chime
from SourceCode.desktop.vision_desktop import DesktopVisionMonitor, SIM_PRESETS
from SourceCode.desktop.win32_shell import Win32TrayAndHotkeyService, detect_silent_scene

LIGHT_PRESETS: list[str] = ["#34d399", "#2dd4bf", "#38bdf8", "#818cf8", "#a78bfa", "#e2e8f0"]
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
CC_RGBINIT = 0x00000001
CC_FULLOPEN = 0x00000002

SCENES = ["办公", "影音", "夜间"]
HIGH_CONFIRM_SECONDS = 15.0

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_MINIMIZEBOX = 0x00020000
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
SW_MINIMIZE = 6
SW_RESTORE = 9
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010


class CHOOSECOLORW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HWND),
        ("rgbResult", wintypes.DWORD),
        ("lpCustColors", ctypes.POINTER(wintypes.DWORD)),
        ("Flags", wintypes.DWORD),
        ("lCustData", ctypes.c_ssize_t),
        ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", wintypes.LPCWSTR),
    ]


def _hex_to_colorref(hex_color: str) -> int:
    s = hex_color.lstrip("#")
    r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return r | (g << 8) | (b << 16)


def _colorref_to_hex(val: int) -> str:
    r = val & 0xFF
    g = (val >> 8) & 0xFF
    b = (val >> 16) & 0xFF
    return f"#{r:02x}{g:02x}{b:02x}"


def _open_native_color_dialog(hwnd: int, init_hex: str, saved_colors: list[str]) -> tuple[str | None, list[str]]:
    cust = (wintypes.DWORD * 16)(*([0x00FFFFFF] * 16))
    for i, hv in enumerate(saved_colors[:16]):
        if HEX_COLOR_RE.match(hv):
            cust[i] = _hex_to_colorref(hv)

    cc = CHOOSECOLORW()
    cc.lStructSize = ctypes.sizeof(CHOOSECOLORW)
    cc.hwndOwner = hwnd or 0
    cc.hInstance = 0
    cc.rgbResult = _hex_to_colorref(init_hex) if HEX_COLOR_RE.match(init_hex) else _hex_to_colorref("#34d399")
    cc.lpCustColors = ctypes.cast(cust, ctypes.POINTER(wintypes.DWORD))
    cc.Flags = CC_RGBINIT | CC_FULLOPEN
    cc.lCustData = 0
    cc.lpfnHook = None
    cc.lpTemplateName = None

    comdlg32 = ctypes.windll.comdlg32
    comdlg32.ChooseColorW.argtypes = [ctypes.POINTER(CHOOSECOLORW)]
    comdlg32.ChooseColorW.restype = wintypes.BOOL
    ok = bool(comdlg32.ChooseColorW(ctypes.byref(cc)))

    updated: list[str] = []
    for i in range(16):
        val = int(cust[i]) & 0x00FFFFFF
        if val != 0x00FFFFFF:
            hv = _colorref_to_hex(val)
            if hv not in updated:
                updated.append(hv)
    picked = _colorref_to_hex(int(cc.rgbResult)) if ok else None
    return picked, updated


class GlintDesktopApp:
    """Unified HCI-scaled single frosted-glass floating card hosting Home + all 4 Settings views."""

    def __init__(
        self,
        start_monitoring: bool = False,
        initial_tab: str = "home",
        force_sim: str | None = None,
        enable_tray: bool = True,
    ) -> None:
        db.init_db()
        ensure_chime_wav()
        self.profile = db.get_profile()

        raw_lang = str(self.profile.get("language", "zh")).strip().lower()
        self.lang = "en" if raw_lang == "en" else "zh"

        raw_theme = str(self.profile.get("glass_theme", DEFAULT_GLASS_THEME)).strip().lower()
        if raw_theme not in GLASS_THEMES:
            raw_theme = DEFAULT_GLASS_THEME
            db.update_profile({"glass_theme": raw_theme})
        self.glass_theme = raw_theme

        default_halo = str(GLASS_THEMES[self.glass_theme]["halo_hex"])
        raw_light = str(self.profile.get("light_color", default_halo)).strip()
        if not HEX_COLOR_RE.match(raw_light):
            raw_light = default_halo
            db.update_profile({"light_color": raw_light})
        self.light_color_hex = raw_light.lower()
        self.picker_h, self.picker_s, self.picker_v = self._hex_to_hsv(self.light_color_hex)

        self.custom_light_colors: list[str] = []
        try:
            raw_saved = json.loads(str(self.profile.get("custom_light_colors", "[]")))
            if isinstance(raw_saved, list):
                for item in raw_saved:
                    s_item = str(item).strip().lower()
                    if HEX_COLOR_RE.match(s_item) and s_item not in self.custom_light_colors:
                        self.custom_light_colors.append(s_item)
        except Exception:
            self.custom_light_colors = []
        self.custom_light_colors = self.custom_light_colors[:16]

        self.scene_mode = str(self.profile.get("scene_mode", "办公"))
        if self.scene_mode == "阅读":
            self.scene_mode = "办公"
        elif self.scene_mode == "视频":
            self.scene_mode = "影音"
        if self.scene_mode not in SCENES:
            self.scene_mode = "办公"

        view_map = {"home": "home", "light": "light", "trends": "trends", "calib": "calib", "settings": "system", "system": "system"}
        self.view = view_map.get(initial_tab, "home")

        self.always_on_top = False
        self.nudge_enabled = True
        self.edge_light_enabled = bool(start_monitoring)
        self.preview_high_mode = False
        self.flow_gate_enabled = True
        self.smart_scene_silence = True
        self._silent_scene_reason = ""
        self.auto_brightness = True
        self.rest_chime_enabled = True
        self.glasses_comp = False
        self.edge_intensity = 0.30
        self.auto_dock_enabled = True
        self._dock_side = "right"
        self._docked_to_edge = False
        self._auto_dock_job: str | None = None
        self._window_hidden = False
        self._root_hwnd = 0
        self._mem_dc = 0
        self._hbitmap = 0
        self._old_bmp = 0
        self._enable_tray = enable_tray
        self.tray_service: Win32TrayAndHotkeyService | None = None
        self.dnd_until = 0.0
        self.snooze_until = 0.0
        self._high_since_ts: float | None = None
        self._seen_auto_reset_seq = 0
        self.session_id: int | None = None
        self.last_db_save_ts = 0.0
        self.last_prediction: dict[str, Any] = {
            "risk_score": 26.0,
            "state_band": "normal",
            "reasons": ["节律平稳"],
            "latency_ms": 0.05,
        }
        self.calibrating = False
        self.calib_started_at = 0.0
        self.calib_progress = 0.0
        self.calib_ears: list[float] = []
        self.calib_dists: list[float] = []
        self.calib_blink_durs: list[float] = []
        self._last_calib_blink_ms = 180.0
        self._insights_cache: dict[str, Any] = db.get_insights()

        self._toast_text = ""
        self._toast_job: str | None = None
        self._hex_popup: tk.Toplevel | None = None

        self.vision = DesktopVisionMonitor(camera_index=0)
        self.vision.set_baseline(
            float(self.profile.get("baseline_ear", 0.29)),
            float(self.profile.get("baseline_dist_cm", 52.0)),
        )
        if force_sim:
            self.vision.set_source_mode("sim", force_sim)

        self.root = tk.Tk()
        self.root.title("Glint")
        self.root.overrideredirect(True)
        self.root.resizable(False, False)

        # Compute HCI ergonomic proportional scale for active display (ISO 9241-303 + Fitts's Law)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.scale = compute_ergonomic_scale(sh)
        _cw, _ch, self._card_pad, self.win_w, self.win_h = get_card_metrics(self.scale)
        self._win_x, self._win_y = self._compute_bottom_right_pos()
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self._win_x}+{self._win_y}")

        self._dragging_window = False
        self._dragging_slider = False
        self._dragging_sv = False
        self._dragging_hue = False
        self._last_drag_render_ts = 0.0
        self._drag_off_x = 0
        self._drag_off_y = 0
        self._hover_id = ""
        self._card_hovered = False
        self._hit_rects: dict[str, tuple[int, int, int, int]] = {}
        self._slider_rect: tuple[int, int, int, int] | None = None
        self._last_sig: tuple[Any, ...] | None = None
        self._frame_cache: dict[tuple[Any, ...], tuple[bytes, dict[str, tuple[int, int, int, int]], tuple[int, int, int, int] | None]] = {}
        self._cur_cursor = ""

        self.root.bind("<Enter>", self._on_enter)
        self.root.bind("<Motion>", self._on_motion)
        self.root.bind("<Leave>", self._on_leave)
        self.root.bind("<ButtonPress-1>", self._on_press)
        self.root.bind("<B1-Motion>", self._on_drag)
        self.root.bind("<ButtonRelease-1>", self._on_release)
        self.root.bind("<Button-3>", self._on_right_click)

        self.edge_overlay = GlobalEdgeLightOverlay(self.root)
        self.nudge_pill = GlobalNudgePill(
            self.root,
            on_rest=self.open_rest_dialog,
            on_not_tired=lambda: self.submit_feedback("not_tired"),
            on_dismiss=lambda: self.submit_feedback("snooze"),
            on_auto_timeout=self._on_nudge_auto_timeout,
            on_expand=self._expand_from_edge,
            on_expand_at=self._expand_at_drop,
            on_toggle_guard=self._toggle_guard_from_dock,
            on_side_changed=self._on_dock_side_changed,
        )
        self.nudge_pill.set_language(self.lang)
        self.nudge_pill.set_glass_theme(self.glass_theme)
        self.rest_dialog = RestCountdownDialog(self.root, on_complete=self._on_rest_completed)

        self._setup_layered_window()
        self._render(force=True)
        self._bring_to_front()

        if self._enable_tray:
            self.tray_service = Win32TrayAndHotkeyService(
                icon_path=ICON_PATH,
                dispatch_ui=lambda fn: self.root.after(0, fn),
                on_toggle_window=self.toggle_window_visibility,
                on_toggle_light=self._toggle_edge_light,
                on_start_rest=self.open_rest_dialog,
                on_toggle_dnd=self.toggle_dnd,
                on_exit=self.shutdown,
            )
            self.tray_service.start()

        if start_monitoring:
            self.toggle_monitoring(force_start=True)

        self.root.after(180, self._sync_edge_light)
        self.root.after(250, self._tick_loop)
        # Choice A: start expanded at bottom-right, then auto-dock into slim right-edge blade once idle
        if self.auto_dock_enabled and self.view == "home":
            self._schedule_auto_dock(3500)

    # ------------------------------------------------------------------ #
    # Bottom-Right Default Anchor & Auto-Hide Right-Edge Dock State Machine
    # ------------------------------------------------------------------ #
    def _compute_edge_anchor_pos(self, side: str = "right") -> tuple[int, int]:
        """Anchor main glass card cleanly at bottom-right or bottom-left above the Windows taskbar."""
        wl, _wt, wr, wb = get_active_monitor_bounds(self.root)
        if side == "left":
            x = max(wl + 12 - self._card_pad, wl + 18 - self._card_pad)
        else:
            x = max(12, wr - self.win_w + self._card_pad - 18)
        y = max(12, wb - self.win_h + self._card_pad - 18)
        return int(x), int(y)

    def _compute_bottom_right_pos(self) -> tuple[int, int]:
        return self._compute_edge_anchor_pos("right")

    def _near_dock_edge(self) -> str | None:
        """Return 'left' or 'right' only when the main card sits near either screen edge; else None."""
        wl, _wt, wr, _wb = get_active_monitor_bounds(self.root)
        card_left = self._win_x + self._card_pad
        card_right = self._win_x + self.win_w - self._card_pad
        dist_left = card_left - wl
        dist_right = wr - card_right
        if dist_left <= 96 or dist_right <= 96:
            return "left" if dist_left <= dist_right else "right"
        return None

    def _on_dock_side_changed(self, side: str) -> None:
        self._dock_side = "left" if side == "left" else "right"

    def _toggle_guard_from_dock(self) -> None:
        """1-click top glowing dot on docked side bar toggles camera blink monitoring without expanding Home."""
        self.toggle_monitoring()

    def _is_cursor_inside_main_card(self) -> bool:
        try:
            pt = POINT()
            if user32.GetCursorPos(ctypes.byref(pt)):
                return (
                    self._win_x <= pt.x <= self._win_x + self.win_w
                    and self._win_y <= pt.y <= self._win_y + self.win_h
                )
        except Exception:
            pass
        return self._card_hovered

    def _cancel_auto_dock(self) -> None:
        if self._auto_dock_job is not None:
            try:
                self.root.after_cancel(self._auto_dock_job)
            except Exception:
                pass
            self._auto_dock_job = None

    def _schedule_auto_dock(self, delay_ms: int = 1500) -> None:
        self._cancel_auto_dock()
        if not self.auto_dock_enabled or self.view != "home" or self._window_hidden or self._docked_to_edge:
            return
        if self._near_dock_edge() is None:
            return
        self._auto_dock_job = self.root.after(delay_ms, self._try_auto_dock)

    def _try_auto_dock(self) -> None:
        self._auto_dock_job = None
        edge = self._near_dock_edge()
        if (
            not self.auto_dock_enabled
            or edge is None
            or self._window_hidden
            or self._docked_to_edge
            or self.view != "home"
            or self._dragging_window
            or self._dragging_slider
            or self._dragging_sv
            or self._dragging_hue
            or self._hex_popup is not None
            or self.calibrating
            or self._is_cursor_inside_main_card()
        ):
            return
        self._dock_side = edge
        self._dock_to_edge()

    def _dock_to_edge(self) -> None:
        """Collapse main home card into the slim flush left/right edge dual-mood frosted card."""
        self._cancel_auto_dock()
        edge = self._near_dock_edge()
        if edge in ("left", "right"):
            self._dock_side = edge
        self._docked_to_edge = True
        self._window_hidden = True
        self._card_hovered = False
        self._hover_id = ""
        try:
            self.root.withdraw()
        except Exception:
            pass
        self._sync_edge_light()

    def _bring_to_front(self) -> None:
        """Guarantee expanded main card rises above all foreground windows even when always_on_top is off."""
        try:
            self.root.deiconify()
            self.root.update_idletasks()
            hwnd = self._root_hwnd or (user32.GetParent(self.root.winfo_id()) or self.root.winfo_id())
            self._root_hwnd = int(hwnd)
            if self._root_hwnd:
                user32.ShowWindow(self._root_hwnd, SW_RESTORE)
                self._present()
                # Topmost pulse promotes window reliably above external foreground apps (browser/IDE)
                user32.SetWindowPos(
                    self._root_hwnd,
                    HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW,
                )
                if not self.always_on_top:
                    user32.SetWindowPos(
                        self._root_hwnd,
                        HWND_NOTOPMOST,
                        0,
                        0,
                        0,
                        0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW,
                    )
                user32.BringWindowToTop(self._root_hwnd)
                user32.SetForegroundWindow(self._root_hwnd)
            self.root.lift()
        except Exception:
            try:
                self.root.lift()
            except Exception:
                pass

    def _expand_from_edge(self) -> None:
        """Reveal full frosted-glass main card anchored cleanly on the docked side and brought to front."""
        self._cancel_auto_dock()
        self._docked_to_edge = False
        self._window_hidden = False
        if not self.preview_high_mode:
            self.nudge_pill.hide()
        self._win_x, self._win_y = self._compute_edge_anchor_pos(self._dock_side)
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self._win_x}+{self._win_y}")
        self._render(force=True)
        self._bring_to_front()
        self.edge_overlay.refresh_monitor_fit()

    def _expand_at_drop(self, drop_cx: int, drop_cy: int) -> None:
        """Unfold dragged side blade directly into full Home card at drop point and bring to front."""
        self._cancel_auto_dock()
        self._docked_to_edge = False
        self._window_hidden = False
        if not self.preview_high_mode:
            self.nudge_pill.hide()
        wl, wt, wr, wb = get_active_monitor_bounds(self.root)
        nx = int(round(drop_cx - self.win_w * 0.5))
        ny = int(round(drop_cy - self.win_h * 0.5))
        nx = max(wl + 12, min(wr - self.win_w - 12, nx))
        ny = max(wt + 12, min(wb - self.win_h - 12, ny))
        self._win_x, self._win_y = nx, ny
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self._win_x}+{self._win_y}")
        self._render(force=True)
        self._bring_to_front()
        self.edge_overlay.refresh_monitor_fit()

    # ------------------------------------------------------------------ #
    # Win32 Layered Single-Card Presentation
    # ------------------------------------------------------------------ #
    def _setup_layered_window(self) -> None:
        try:
            if ICON_PATH.exists():
                self.root.iconbitmap(default=str(ICON_PATH))
            self.root.update_idletasks()
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            self._root_hwnd = int(hwnd)
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style |= WS_EX_APPWINDOW | WS_EX_LAYERED
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            style |= WS_MINIMIZEBOX
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)

            if ICON_PATH.exists():
                user32.LoadImageW.restype = ctypes.c_void_p
                h_small = user32.LoadImageW(None, str(ICON_PATH), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                h_big = user32.LoadImageW(None, str(ICON_PATH), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
                if h_small:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
                if h_big:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
                self._hicon_refs = (h_small, h_big)
        except Exception:
            pass

    def _free_gdi(self) -> None:
        if self._mem_dc and self._old_bmp:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
            self._old_bmp = 0
        if self._hbitmap:
            gdi32.DeleteObject(self._hbitmap)
            self._hbitmap = 0
        if self._mem_dc:
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = 0
        self._dib_size = None
        self._bits_ptr = 0

    # Allocate/reuse persistent GDI DIB section so hover frames have zero kernel alloc overhead
    def _ensure_dib(self, w: int, h: int) -> None:
        if self._mem_dc and self._hbitmap and getattr(self, "_dib_size", None) == (w, h):
            return
        self._free_gdi()
        hdc_screen = user32.GetDC(0)
        self._mem_dc = gdi32.CreateCompatibleDC(hdc_screen)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bits_ptr = ctypes.c_void_p()
        self._hbitmap = gdi32.CreateDIBSection(
            hdc_screen, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0
        )
        self._old_bmp = gdi32.SelectObject(self._mem_dc, self._hbitmap)
        self._bits_ptr = bits_ptr.value
        self._dib_size = (w, h)
        user32.ReleaseDC(0, hdc_screen)

    def _upload_bgra(self, bgra: np.ndarray | bytes, w: int = 0, h: int = 0) -> None:
        if isinstance(bgra, bytes):
            raw = bgra
            self._ensure_dib(w or self.win_w, h or self.win_h)
        else:
            bh, bw, _ = bgra.shape
            raw = np.ascontiguousarray(bgra).tobytes()
            self._ensure_dib(bw, bh)
        ctypes.memmove(self._bits_ptr, raw, len(raw))

    def _present(self) -> None:
        if not self._root_hwnd or not self._mem_dc or self._window_hidden:
            return
        hdc_screen = user32.GetDC(0)
        pt_dst = POINT(int(self._win_x), int(self._win_y))
        sz = SIZE(self.win_w, self.win_h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self._root_hwnd,
            hdc_screen,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            self._mem_dc,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        user32.ReleaseDC(0, hdc_screen)

    def _build_state(self) -> UnifiedCardState:
        snap = self.vision.get_snapshot()
        pred = self.last_prediction
        band = str(pred.get("state_band", "normal"))
        score = pred.get("risk_score")
        if not self.vision.is_running:
            score_txt, blink_val, cmin, is_high = "--", None, 0.0, False
        elif band == "paused" or score is None:
            score_txt = "--"
            blink_val = None
            cmin = float(snap.features.get("continuous_screen_min", 0.0))
            is_high = False
        else:
            score_txt = str(int(round(float(score))))
            blink_val = float(snap.features.get("blink_rate_1m", 15.0))
            cmin = float(snap.features.get("continuous_screen_min", 0.0))
            is_high = (band == "high") or self.preview_high_mode

        ins = self._insights_cache
        return UnifiedCardState(
            view=self.view,
            lang=self.lang,
            scale=self.scale,
            hover_id=self._hover_id,
            card_hovered=self._card_hovered,
            toast_text=self._toast_text,
            score_text=score_txt,
            is_high=is_high,
            is_running=self.vision.is_running,
            screen_min=round(cmin, 1),
            blink_rate=None if blink_val is None else round(blink_val, 0),
            nudge_on=self.nudge_enabled,
            halo_on=self.edge_light_enabled,
            guard_on=self.vision.is_running,
            dnd_on=self.dnd_until > time.time(),
            glass_theme=self.glass_theme,
            light_color_hex=self.light_color_hex,
            picker_h=self.picker_h,
            picker_s=self.picker_s,
            picker_v=self.picker_v,
            light_presets=list(LIGHT_PRESETS),
            saved_colors=list(self.custom_light_colors),
            auto_brightness=self.auto_brightness,
            edge_intensity=self.edge_intensity,
            smart_silence=self.smart_scene_silence,
            flow_gate=self.flow_gate_enabled,
            preview_high=self.preview_high_mode,
            sample_count=int(ins.get("sample_count", 0)),
            avg_blink=float(ins.get("avg_blink_rate", 0.0)),
            breaks_done=int(ins.get("micro_breaks_done", 0)),
            trend_buckets=list(ins.get("buckets", [])),
            bias_offset=float(self.profile.get("bias_offset", 0.0)),
            calibrating=self.calibrating,
            calib_progress=self.calib_progress,
            calib_blink_ms=self._last_calib_blink_ms,
            calib_dist_cm=float(self.profile.get("baseline_dist_cm", 52.0)),
            glasses_comp=self.glasses_comp,
            high_threshold=HIGH_FATIGUE_THRESHOLD,
            scene_mode=self.scene_mode,
            source_mode=snap.source_mode,
            sim_preset=snap.sim_preset,
            rest_chime=self.rest_chime_enabled,
            always_on_top=self.always_on_top,
        )

    def _render(self, force: bool = False) -> None:
        st = self._build_state()
        sig = (
            st.view,
            st.lang,
            st.hover_id,
            st.card_hovered,
            st.toast_text,
            st.score_text,
            st.is_high,
            st.is_running,
            int(round(st.screen_min)),
            st.blink_rate,
            st.nudge_on,
            st.halo_on,
            st.guard_on,
            st.dnd_on,
            st.glass_theme,
            st.light_color_hex,
            round(st.picker_h, 3),
            round(st.picker_s, 3),
            round(st.picker_v, 3),
            tuple(st.saved_colors),
            st.auto_brightness,
            round(st.edge_intensity, 2),
            st.smart_silence,
            st.flow_gate,
            st.preview_high,
            st.sample_count,
            st.breaks_done,
            st.bias_offset,
            st.calibrating,
            round(st.calib_progress, 2),
            st.glasses_comp,
            st.scene_mode,
            st.source_mode,
            st.sim_preset,
            st.rest_chime,
            st.always_on_top,
        )
        if force or sig != self._last_sig:
            self._last_sig = sig
            cached = None if force else self._frame_cache.get(sig)
            if cached is not None:
                raw_bytes, hits, slider_rect = cached
                self._hit_rects = hits
                self._slider_rect = slider_rect
                self._upload_bgra(raw_bytes, self.win_w, self.win_h)
            else:
                bgra, hits, slider_rect = render_unified_card_bgra(st)
                raw_bytes = np.ascontiguousarray(bgra).tobytes()
                self._hit_rects = hits
                self._slider_rect = slider_rect
                if len(self._frame_cache) >= 48:
                    self._frame_cache.pop(next(iter(self._frame_cache)))
                self._frame_cache[sig] = (raw_bytes, hits, slider_rect)
                self._upload_bgra(raw_bytes, self.win_w, self.win_h)
        self._present()

    def switch_view(self, view: str) -> None:
        if view in ("home", "light", "trends", "calib", "system", "picker"):
            self.view = view
            self._hover_id = ""
            if view != "home":
                self._cancel_auto_dock()
            if view == "trends":
                self._insights_cache = db.get_insights()
            elif view == "calib":
                self.profile = db.get_profile()
            elif view == "picker":
                self.picker_h, self.picker_s, self.picker_v = self._hex_to_hsv(self.light_color_hex)
            self._render(force=True)

    @staticmethod
    def _hex_to_hsv(hex_col: str) -> tuple[float, float, float]:
        s = hex_col.lstrip("#")
        if len(s) != 6:
            return (0.438, 0.754, 0.827)
        r, g, b = int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0
        return colorsys.rgb_to_hsv(r, g, b)

    def _apply_picker_hsv(self, persist: bool = False) -> None:
        r, g, b = colorsys.hsv_to_rgb(self.picker_h, self.picker_s, self.picker_v)
        hv = f"#{int(round(r * 255)):02x}{int(round(g * 255)):02x}{int(round(b * 255)):02x}"
        self.light_color_hex = hv
        if persist:
            db.update_profile({"light_color": hv})
        self._sync_edge_light()
        self._render()

    def _update_sv_from_xy(self, x: int, y: int) -> None:
        rect = self._hit_rects.get("sv_pad")
        if not rect:
            return
        x1, y1, x2, y2 = rect
        self.picker_s = max(0.0, min(1.0, (x - x1) / max(1.0, float(x2 - x1))))
        self.picker_v = max(0.0, min(1.0, 1.0 - (y - y1) / max(1.0, float(y2 - y1))))
        now = time.perf_counter()
        if now - self._last_drag_render_ts >= 0.025:
            self._last_drag_render_ts = now
            self._apply_picker_hsv(persist=False)

    def _update_hue_from_x(self, x: int) -> None:
        rect = self._hit_rects.get("hue_bar")
        if not rect:
            return
        x1, _y1, x2, _y2 = rect
        self.picker_h = max(0.0, min(0.999, (x - x1) / max(1.0, float(x2 - x1))))
        now = time.perf_counter()
        if now - self._last_drag_render_ts >= 0.025:
            self._last_drag_render_ts = now
            self._apply_picker_hsv(persist=False)

    def _show_toast(self, text: str) -> None:
        self._toast_text = text
        self._render(force=True)
        if self._toast_job:
            try:
                self.root.after_cancel(self._toast_job)
            except Exception:
                pass
        self._toast_job = self.root.after(2000, self._clear_toast)

    def _clear_toast(self) -> None:
        self._toast_text = ""
        self._toast_job = None
        self._render()

    # ------------------------------------------------------------------ #
    # Mouse & Direct Slider Interaction
    # ------------------------------------------------------------------ #
    def _hit_test(self, x: int, y: int) -> str:
        # Check reverse order so inner pills take priority over card rows
        for hid, (x1, y1, x2, y2) in reversed(list(self._hit_rects.items())):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return hid
        return ""

    def _set_cursor(self, name: str) -> None:
        if name != self._cur_cursor:
            self._cur_cursor = name
            self.root.configure(cursor=name)

    def _on_enter(self, event: tk.Event) -> None:
        self._cancel_auto_dock()
        self._card_hovered = True
        nh = self._hit_test(event.x, event.y)
        self._hover_id = nh
        self._set_cursor("hand2" if nh else "")
        self._render()

    def _on_motion(self, event: tk.Event) -> None:
        self._cancel_auto_dock()
        nh = self._hit_test(event.x, event.y)
        if not self._card_hovered or nh != self._hover_id:
            self._card_hovered = True
            self._hover_id = nh
            self._set_cursor("hand2" if nh else "")
            self._render()

    def _on_leave(self, _event: tk.Event) -> None:
        if self._card_hovered or self._hover_id:
            self._card_hovered = False
            self._hover_id = ""
            self._set_cursor("")
            self._render()
        if self.auto_dock_enabled and self.view == "home" and not self._dragging_window:
            self._schedule_auto_dock(1500)

    def _update_slider_from_x(self, x: int) -> None:
        if self._slider_rect is None:
            return
        x1, _y1, x2, _y2 = self._slider_rect
        ratio = max(0.0, min(1.0, (x - x1) / max(1.0, float(x2 - x1))))
        self.auto_brightness = False
        self.edge_intensity = round(0.15 + 0.85 * ratio, 3)
        self._sync_edge_light()
        self._render()

    def _on_press(self, event: tk.Event) -> None:
        hid = self._hit_test(event.x, event.y)
        if hid == "bright_slider":
            self._dragging_slider = True
            self._dragging_window = False
            self._update_slider_from_x(event.x)
            return
        if hid == "sv_pad":
            self._dragging_sv = True
            self._dragging_window = False
            self._last_drag_render_ts = 0.0
            self._update_sv_from_xy(event.x, event.y)
            return
        if hid == "hue_bar":
            self._dragging_hue = True
            self._dragging_window = False
            self._last_drag_render_ts = 0.0
            self._update_hue_from_x(event.x)
            return
        if hid:
            self._dragging_window = False
            self._dragging_slider = False
            self._handle_click(hid)
            return
        self._dragging_window = True
        self._drag_off_x = event.x_root - self._win_x
        self._drag_off_y = event.y_root - self._win_y

    def _on_drag(self, event: tk.Event) -> None:
        if self._dragging_slider:
            self._update_slider_from_x(event.x)
            return
        if self._dragging_sv:
            self._update_sv_from_xy(event.x, event.y)
            return
        if self._dragging_hue:
            self._update_hue_from_x(event.x)
            return
        if not self._dragging_window:
            return
        self._win_x = event.x_root - self._drag_off_x
        self._win_y = event.y_root - self._drag_off_y
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self._win_x}+{self._win_y}")
        self._present()

    def _on_release(self, _event: tk.Event) -> None:
        self._dragging_slider = False
        if self._dragging_sv or self._dragging_hue:
            self._dragging_sv = False
            self._dragging_hue = False
            self._apply_picker_hsv(persist=True)
        if self._dragging_window:
            self._dragging_window = False
            edge = self._near_dock_edge()
            if edge in ("left", "right"):
                self._dock_side = edge
            else:
                self._cancel_auto_dock()
            self.edge_overlay.refresh_monitor_fit()

    def _on_right_click(self, event: tk.Event) -> None:
        hid = self._hit_test(event.x, event.y)
        if hid.startswith("saved_"):
            idx = int(hid.split("_")[1])
            if 0 <= idx < len(self.custom_light_colors):
                hv = self.custom_light_colors.pop(idx)
                self._persist_custom_light_colors()
                self._show_toast(f"Removed {hv.upper()}" if self.lang == "en" else f"已删除 {hv.upper()}")

    def _handle_click(self, hid: str) -> None:
        # Navigation
        if hid == "open_settings":
            self.switch_view("light")
        elif hid == "back_home":
            self.switch_view("home")
        elif hid in ("back_light", "picker_done"):
            db.update_profile({"light_color": self.light_color_hex})
            self.switch_view("light")
        elif hid == "tab_light":
            self.switch_view("light")
        elif hid == "tab_trends":
            self.switch_view("trends")
        elif hid == "tab_calib":
            self.switch_view("calib")
        elif hid == "tab_system":
            self.switch_view("system")
        elif hid == "min_btn" or hid == "to_tray":
            self._minimize_to_taskbar()
        elif hid == "close_btn" or hid == "quit_app":
            self.shutdown()
        # Home controls
        elif hid == "status_dot" or hid == "toggle_guard":
            self.toggle_monitoring()
        elif hid == "toggle_nudge":
            self.nudge_enabled = not self.nudge_enabled
            if not self.nudge_enabled:
                self.nudge_pill.hide()
            self._sync_edge_light()
            self._render()
        elif hid == "toggle_halo":
            self._toggle_edge_light()
        elif hid == "toggle_dnd":
            self.toggle_dnd()
        elif hid == "cta_rest":
            self.open_rest_dialog()
        # Halo / Light tab
        elif hid.startswith("theme_"):
            tkey = hid[6:]
            if tkey in GLASS_THEMES:
                self.set_glass_theme(tkey)
        elif hid == "edit_hex":
            self._open_inline_hex_prompt()
        elif hid == "open_picker":
            self._open_color_picker()
        elif hid == "save_color":
            self._save_current_light_color()
        elif hid.startswith("preset_"):
            idx = int(hid.split("_")[1])
            if 0 <= idx < len(LIGHT_PRESETS):
                self.set_light_color(LIGHT_PRESETS[idx])
        elif hid.startswith("saved_"):
            idx = int(hid.split("_")[1])
            if 0 <= idx < len(self.custom_light_colors):
                self.set_light_color(self.custom_light_colors[idx])
        elif hid == "toggle_auto_bright":
            self.auto_brightness = not self.auto_brightness
            self._render()
        elif hid == "toggle_silence":
            self.smart_scene_silence = not self.smart_scene_silence
            if not self.smart_scene_silence:
                self._silent_scene_reason = ""
            self._sync_edge_light()
            self._render()
        elif hid == "toggle_flow":
            self.flow_gate_enabled = not self.flow_gate_enabled
            self._sync_edge_light()
            self._render()
        elif hid == "toggle_preview":
            self._toggle_high_preview()
        # Trends tab
        elif hid == "fb_not_tired":
            self.submit_feedback("not_tired")
        elif hid == "fb_eye_dry":
            self.submit_feedback("eye_dry")
        elif hid == "export_csv":
            self._export_csv()
        # Calib tab
        elif hid == "toggle_glasses":
            self.glasses_comp = not self.glasses_comp
            self._render()
        elif hid == "start_calib":
            self.start_quick_calibration()
        # System tab
        elif hid == "lang_zh":
            self.set_language("zh")
        elif hid == "lang_en":
            self.set_language("en")
        elif hid.startswith("scene_"):
            sc = hid[6:]
            if sc in SCENES:
                self.scene_mode = sc
                db.update_profile({"scene_mode": sc})
                self._render()
        elif hid.startswith("src_"):
            mode = hid[4:]
            self.vision.set_source_mode(mode)
            if mode == "camera" and not self.vision.is_running:
                self.toggle_monitoring(force_start=True)
            self._render(force=True)
        elif hid.startswith("sim_"):
            preset = hid[4:]
            self.vision.set_source_mode("sim", preset)
            if not self.vision.is_running:
                self.toggle_monitoring(force_start=True)
            self._render(force=True)
        elif hid == "test_chime":
            play_rest_complete_chime()
        elif hid == "toggle_chime":
            self.rest_chime_enabled = not self.rest_chime_enabled
            self._render()
        elif hid == "toggle_pin":
            self.always_on_top = not self.always_on_top
            self.root.attributes("-topmost", self.always_on_top)
            self._render()
        elif hid == "clear_data":
            self._clear_local_data()

    # ------------------------------------------------------------------ #
    # Compact Inline Frosted #HEX Prompt (No Heavy Settings Window!)
    # ------------------------------------------------------------------ #
    def _open_inline_hex_prompt(self) -> None:
        if self._hex_popup is not None:
            try:
                self._hex_popup.destroy()
            except Exception:
                pass
            self._hex_popup = None

        pop = tk.Toplevel(self.root)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        pop.attributes("-alpha", 0.96)
        pop.configure(bg="#202632")
        pw, ph = 228, 46
        px = self._win_x + (self.win_w - pw) // 2
        py = self._win_y + int(self.win_h * 0.28)
        pop.geometry(f"{pw}x{ph}+{px}+{py}")
        apply_win11_glass_frame(pop, border_rgb=(138, 148, 166))

        var = tk.StringVar(value=self.light_color_hex.upper())
        row = tk.Frame(pop, bg="#202632", padx=10, pady=8)
        row.pack(fill="both", expand=True)
        ent = tk.Entry(
            row, textvariable=var, width=10, bg="#141821", fg="#F3F6FB",
            insertbackground="#F3F6FB", relief="flat", font=("Consolas", 11, "bold"),
            highlightthickness=1, highlightbackground="#495366", highlightcolor="#E8EEF7", justify="center"
        )
        ent.pack(side="left", fill="y", padx=(0, 8))
        ent.select_range(0, "end")
        ent.focus_force()

        def apply_and_close(_e: Any = None) -> None:
            val = var.get()
            try:
                pop.destroy()
            except Exception:
                pass
            self._hex_popup = None
            self.set_light_color(val)

        ok_lbl = tk.Label(row, text="OK" if self.lang == "en" else "应用", fg="#0E1117", bg="#E8EEF7", font=("Microsoft YaHei UI", 9, "bold"), padx=12, cursor="hand2")
        ok_lbl.pack(side="right", fill="y")
        ok_lbl.bind("<Button-1>", apply_and_close)
        ent.bind("<Return>", apply_and_close)
        ent.bind("<Escape>", lambda _e: pop.destroy())
        pop.bind("<FocusOut>", lambda _e: pop.after(120, lambda: pop.destroy() if pop.winfo_exists() and not pop.focus_get() else None))
        self._hex_popup = pop

    # ------------------------------------------------------------------ #
    # Core Actions (All Features Preserved)
    # ------------------------------------------------------------------ #
    def set_language(self, lang: str) -> None:
        target = "en" if lang == "en" else "zh"
        if target == self.lang:
            return
        self.lang = target
        db.update_profile({"language": self.lang})
        self.nudge_pill.set_language(self.lang)
        self._render(force=True)

    def _minimize_to_taskbar(self) -> None:
        self._cancel_auto_dock()
        if self.tray_service is not None:
            self._docked_to_edge = False
            self._window_hidden = True
            self.nudge_pill.hide()
            self.root.withdraw()
            return
        try:
            ctypes.windll.user32.ShowWindow(self._root_hwnd, SW_MINIMIZE)
        except Exception:
            self.root.iconify()

    def toggle_window_visibility(self) -> None:
        if self._window_hidden or self._docked_to_edge or str(self.root.state()) in ("withdrawn", "iconic"):
            self._expand_from_edge()
        else:
            self._dock_to_edge()

    def toggle_monitoring(self, force_start: bool = False) -> None:
        if not self.vision.is_running or force_start:
            self.vision.start()
            snap = self.vision.get_snapshot()
            self.session_id = db.create_session(self.scene_mode, f"desktop_{snap.source_mode}")
            self.edge_light_enabled = True
            self._sync_edge_light()
            self._render(force=True)
        else:
            self.vision.stop()
            self.preview_high_mode = False
            self.edge_light_enabled = False
            self.nudge_pill.hide()
            self._sync_edge_light()
            self._render(force=True)

    def _toggle_edge_light(self) -> None:
        self.edge_light_enabled = not self.edge_light_enabled
        if not self.edge_light_enabled:
            self.preview_high_mode = False
            self.nudge_pill.hide()
        self._sync_edge_light()
        self._render()

    def _toggle_high_preview(self) -> None:
        self.preview_high_mode = not self.preview_high_mode
        if self.preview_high_mode:
            self.edge_light_enabled = True
        else:
            self.nudge_pill.hide()
        self._sync_edge_light()
        self._render()

    def set_glass_theme(self, theme_key: str) -> None:
        """Switch frosted-glass theme and automatically sync default edge-halo color to match."""
        if theme_key not in GLASS_THEMES:
            return
        self.glass_theme = theme_key
        matched_halo = str(GLASS_THEMES[theme_key]["halo_hex"]).lower()
        self.light_color_hex = matched_halo
        self.picker_h, self.picker_s, self.picker_v = self._hex_to_hsv(self.light_color_hex)
        db.update_profile({"glass_theme": self.glass_theme, "light_color": self.light_color_hex})
        self.nudge_pill.set_glass_theme(self.glass_theme)
        self._sync_edge_light()
        t_lbl = GLASS_THEMES[theme_key]["en"] if self.lang == "en" else GLASS_THEMES[theme_key]["zh"]
        self._show_toast(f"{t_lbl} · {matched_halo.upper()}")

    def set_light_color(self, raw_hex: str) -> None:
        s = raw_hex.strip()
        if not s.startswith("#"):
            s = "#" + s
        if not HEX_COLOR_RE.match(s):
            self._show_toast("Invalid #HEX" if self.lang == "en" else "请输入 6 位 #HEX 色值")
            return
        self.light_color_hex = s.lower()
        self.picker_h, self.picker_s, self.picker_v = self._hex_to_hsv(self.light_color_hex)
        db.update_profile({"light_color": self.light_color_hex})
        self._sync_edge_light()
        self._render(force=True)

    def _persist_custom_light_colors(self) -> None:
        self.custom_light_colors = self.custom_light_colors[:16]
        db.update_profile({"custom_light_colors": json.dumps(self.custom_light_colors)})
        self._render(force=True)

    def _save_current_light_color(self) -> None:
        hv = self.light_color_hex.lower()
        if not HEX_COLOR_RE.match(hv) or hv in self.custom_light_colors:
            return
        self.custom_light_colors.insert(0, hv)
        self._persist_custom_light_colors()
        self._show_toast(f"Saved {hv.upper()}" if self.lang == "en" else f"已收藏 {hv.upper()}")

    def _open_color_picker(self) -> None:
        # V7.2: Open unified frosted-glass HSV color picker right inside the same Glint card!
        self.switch_view("picker")

    def _sync_edge_light(self) -> None:
        now = time.time()
        in_dnd = self.dnd_until > now
        scene_silenced = self.smart_scene_silence and bool(self._silent_scene_reason) and (not self.preview_high_mode)

        snap = self.vision.get_snapshot()
        band = str(self.last_prediction.get("state_band", "normal"))
        score = self.last_prediction.get("risk_score")
        cmin = float(snap.features.get("continuous_screen_min", 0.0))
        if not self.vision.is_running or band == "paused" or score is None:
            score_txt = "--"
        else:
            score_txt = str(int(round(float(score))))

        is_high = self.preview_high_mode or (self.vision.is_running and band == "high")
        if is_high and not self.preview_high_mode:
            if self._high_since_ts is None:
                self._high_since_ts = now
        elif not is_high:
            self._high_since_ts = None

        in_snooze = self.snooze_until > now
        sustained_ok = self.preview_high_mode or (
            self._high_since_ts is not None and (now - self._high_since_ts) >= HIGH_CONFIRM_SECONDS
        )
        fatigue_mood_active = is_high and sustained_ok and (not in_dnd) and (not in_snooze) and (
            self.preview_high_mode or self.nudge_enabled
        )

        # 1) Sync 4-edge feathered halo
        if in_dnd or scene_silenced or not self.edge_light_enabled:
            self.edge_overlay.hide()
        elif is_high:
            self.edge_overlay.set_state("high", self.light_color_hex, self.edge_intensity)
        else:
            self.edge_overlay.set_state("normal", self.light_color_hex, self.edge_intensity)

        # 2) Sync unified dual-mood right-edge docked mini card (calm silver-white <-> fatigue warm-amber)
        if scene_silenced:
            self.nudge_pill.hide()
            return

        # Bottom-up edge light filament progress follows live fatigue score (0% -> 100% fills full docked edge)
        edge_prog = 0.0 if score_txt == "--" else max(0.0, min(1.0, float(score) / 100.0))

        if self.preview_high_mode:
            self.nudge_pill.show_dock(
                mood="fatigue",
                score_text="86" if score_txt == "--" else score_txt,
                screen_ratio=1.0,
                is_running=True,
                lang=self.lang,
                preview_sticky=True,
                side=self._dock_side,
                glass_theme=self.glass_theme,
            )
        elif self._docked_to_edge:
            # Always show slim flush edge card when docked on left/right edge; morphs in-place calm -> fatigue!
            self.nudge_pill.show_dock(
                mood="fatigue" if fatigue_mood_active else "calm",
                score_text=score_txt,
                screen_ratio=edge_prog,
                is_running=self.vision.is_running,
                lang=self.lang,
                preview_sticky=False,
                side=self._dock_side,
                glass_theme=self.glass_theme,
            )
        elif self._window_hidden:
            # Hidden in system tray: still gently show warm-amber blade on confirmed fatigue + idle gap
            flow_ok = (not self.flow_gate_enabled) or (snap.idle_seconds >= 3.0)
            if fatigue_mood_active and flow_ok:
                self.nudge_pill.show_dock(
                    mood="fatigue",
                    score_text=score_txt,
                    screen_ratio=edge_prog,
                    is_running=self.vision.is_running,
                    lang=self.lang,
                    preview_sticky=False,
                    side=self._dock_side,
                    glass_theme=self.glass_theme,
                )
            else:
                self.nudge_pill.hide()
        else:
            # Main card currently expanded on screen: hide dock blade to avoid duplicate cards
            self.nudge_pill.hide()

    def _on_nudge_auto_timeout(self) -> None:
        self.snooze_until = time.time() + 720.0

    def open_rest_dialog(self) -> None:
        self.nudge_pill.hide()
        self.rest_dialog.open(lang=self.lang, scale=self.scale, glass_theme=self.glass_theme)

    def _on_rest_completed(self) -> None:
        if self.rest_chime_enabled:
            play_rest_complete_chime()
        risk = float(self.last_prediction.get("risk_score") or 0.0)
        reasons = list(self.last_prediction.get("reasons") or [])
        db.record_feedback_and_calibrate(self.session_id, "rest_done", risk, reasons)
        self.vision.reset_continuous_timer()
        self.preview_high_mode = False
        self._high_since_ts = None
        self.snooze_until = time.time() + 600.0
        self._insights_cache = db.get_insights()
        self._sync_edge_light()
        self._render(force=True)

    def toggle_dnd(self) -> None:
        now = time.time()
        if self.dnd_until > now:
            self.dnd_until = 0.0
        else:
            self.dnd_until = now + 1800.0
            self.preview_high_mode = False
        self._sync_edge_light()
        self._render()

    def submit_feedback(self, feedback_type: str) -> None:
        risk = float(self.last_prediction.get("risk_score") or 0.0)
        reasons = list(self.last_prediction.get("reasons") or [])
        res = db.record_feedback_and_calibrate(self.session_id, feedback_type, risk, reasons)
        self.profile = db.get_profile()
        if feedback_type == "not_tired":
            self.snooze_until = time.time() + 900.0
            self._high_since_ts = None
            self.nudge_pill.hide()
            self._show_toast(f"Offset {res['bias_after']:+.1f}" if self.lang == "en" else f"偏移 {res['bias_after']:+.1f}")
        elif feedback_type == "eye_dry":
            self.snooze_until = 0.0
            self._show_toast(f"Offset {res['bias_after']:+.1f}" if self.lang == "en" else f"偏移 {res['bias_after']:+.1f}")
        elif feedback_type == "snooze":
            self.snooze_until = time.time() + 900.0
            self._high_since_ts = None
            self.nudge_pill.hide()
        self._render()

    def start_quick_calibration(self) -> None:
        if not self.vision.is_running:
            self.toggle_monitoring(force_start=True)
        self.calibrating = True
        self.calib_started_at = time.time()
        self.calib_progress = 0.05
        self.calib_ears.clear()
        self.calib_dists.clear()
        self.calib_blink_durs.clear()
        self._render(force=True)

    def _clear_local_data(self) -> None:
        db.clear_all_records()
        self.profile = db.get_profile()
        self._insights_cache = db.get_insights()
        self._show_toast("Cleared" if self.lang == "en" else "已清空")

    def _export_csv(self) -> None:
        out_dir = ROOT / "SourceCode" / "backend" / "data"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"glint_desktop_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with db.get_conn() as conn:
            rows = conn.execute(
                "SELECT ts, blink_rate_1m, viewing_dist_cm, continuous_screen_min, risk_score, state_band, confidence FROM minute_features ORDER BY id DESC LIMIT 500"
            ).fetchall()
        with out_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "blink_rate_1m", "viewing_dist_cm", "continuous_min", "risk_score", "state_band", "confidence"])
            for r in rows:
                writer.writerow([r["ts"], r["blink_rate_1m"], r["viewing_dist_cm"], r["continuous_screen_min"], r["risk_score"], r["state_band"], r["confidence"]])
        self._show_toast(f"CSV ({len(rows)})" if self.lang == "en" else f"已导出 {len(rows)} 条")

    def _compute_ambient_target_brightness(self, snap: Any) -> float:
        if snap.camera_active and snap.source_mode == "camera" and snap.luma > 1.0:
            norm = max(0.0, min(1.0, (float(snap.luma) - 45.0) / 120.0))
            return round(0.18 + 0.20 * norm, 3)
        hour = datetime.now().hour
        if 8 <= hour < 18:
            return 0.36
        if 18 <= hour < 22:
            return 0.28
        return 0.18

    # ------------------------------------------------------------------ #
    # Main 1-Second Loop
    # ------------------------------------------------------------------ #
    def _tick_loop(self) -> None:
        now = time.time()
        snap = self.vision.get_snapshot()

        if self.dnd_until > 0 and self.dnd_until <= now:
            self.dnd_until = 0.0

        if self.vision.is_running:
            if snap.auto_reset_seq > self._seen_auto_reset_seq:
                self._seen_auto_reset_seq = snap.auto_reset_seq
                self.preview_high_mode = False
                self._high_since_ts = None
                self.snooze_until = 0.0
                self.nudge_pill.hide()

            if self.calibrating:
                elapsed = now - self.calib_started_at
                self.calib_progress = min(1.0, elapsed / 10.0)
                self.calib_ears.append(snap.raw_ear_proxy)
                self.calib_dists.append(float(snap.features.get("viewing_dist_cm", 52.0)))
                self.calib_blink_durs.append(float(snap.features.get("mean_blink_dur_ms", 180.0)))
                if elapsed >= 10.0:
                    self.calibrating = False
                    mean_ear = round(sum(self.calib_ears) / max(1, len(self.calib_ears)), 3)
                    mean_dist = round(sum(self.calib_dists) / max(1, len(self.calib_dists)), 1)
                    self._last_calib_blink_ms = round(sum(self.calib_blink_durs) / max(1, len(self.calib_blink_durs)), 1)
                    db.update_profile({"baseline_ear": mean_ear, "baseline_dist_cm": mean_dist, "calibrated": 1})
                    self.profile = db.get_profile()
                    self.vision.set_baseline(mean_ear, mean_dist)
                    self._show_toast("Calibrated" if self.lang == "en" else "校准完成")

            pred = desktop_engine.predict(
                features=snap.features,
                bias_offset=float(self.profile.get("bias_offset", 0.0)),
                scene_mode=self.scene_mode,
                confidence=snap.confidence,
                glasses_comp=self.glasses_comp,
            )
            self.last_prediction = pred
            score = pred["risk_score"]
            band = pred["state_band"]
            if score is not None and (now - self.last_db_save_ts) >= 10.0:
                self.last_db_save_ts = now
                db.record_feature(self.session_id, snap.features, float(score), band, snap.confidence)
                if self.view == "trends":
                    self._insights_cache = db.get_insights()

        if self.smart_scene_silence:
            silenced, reason = detect_silent_scene(self._root_hwnd)
            self._silent_scene_reason = reason if silenced else ""
        else:
            self._silent_scene_reason = ""

        if self.auto_brightness:
            target_b = self._compute_ambient_target_brightness(snap)
            new_b = round(0.82 * self.edge_intensity + 0.18 * target_b, 3)
            if abs(new_b - self.edge_intensity) >= 0.005:
                self.edge_intensity = new_b

        self._sync_edge_light()
        self.edge_overlay.refresh_monitor_fit()
        self._render()
        self.root.after(900, self._tick_loop)

    def shutdown(self) -> None:
        if self.tray_service is not None:
            self.tray_service.stop()
            self.tray_service = None
        self.vision.stop()
        self.rest_dialog.close()
        self.nudge_pill.destroy()
        self.edge_overlay.destroy()
        self._free_gdi()
        try:
            if self._hex_popup:
                self._hex_popup.destroy()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.protocol("WM_DELETE_WINDOW", self.shutdown)
        self.root.mainloop()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Glint V7.1 Unified HCI-Scaled Frosted-Glass Desktop App")
    parser.add_argument("--autostart", action="store_true", help="Start monitoring immediately on launch")
    parser.add_argument("--sim", choices=list(SIM_PRESETS.keys()), default=None, help="Start in simulation preset mode")
    parser.add_argument("--tab", choices=["home", "light", "trends", "calib", "settings", "system"], default="home")
    args = parser.parse_args()

    app = GlintDesktopApp(start_monitoring=args.autostart, initial_tab=args.tab, force_sim=args.sim)
    app.run()


if __name__ == "__main__":
    main()
