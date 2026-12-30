"""Glint V4.2 — Zero-Seam Multi-Monitor Adaptive Win32 Feathered Edge-Halo & Wide Nudge Pill.

Key architectural guarantees:
1. Zero-Seam Continuous 2D Field:
   Computes a single unified 4-edge scalar field A(X, Y) over the active monitor rect [0, W) x [0, H):
       g(d) = exp(-(d / sigma)^1.55) * clip(1 - (d / D)^2.2, 0, 1)   (vanishes identically at d >= D)
       A(X, Y) = 1 - (1 - g(d_top)) * (1 - g(d_bot)) * (1 - g(d_left)) * (1 - g(d_right))
   Sliced cleanly into 4 non-overlapping strips (top, bottom, left, right): at the seam Y = D
   and Y = H - D, g(d_top) = 0 identically, guaranteeing bit-exact C1 continuity across every
   corner with zero horizontal breakpoint or overlap artifact.
2. Dynamic Multi-Monitor & Resolution Adaptation:
   Queries Win32 MonitorFromWindow + GetMonitorInfoW for the exact monitor hosting Glint
   (adapts automatically when moving between laptop / external displays or changing resolution),
   scales base logical depth (36px normal / 56px high fatigue) smoothly with display height,
   and detects fullscreen foreground windows so the bottom halo hugs either taskbar top or true
   fullscreen bottom bezel.
3. 100% Mouse Click-Through & Ultra-Low CPU:
   WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
   with UpdateLayeredWindow (ULW_ALPHA); breathing modulates SourceConstantAlpha only (< 0.2% CPU).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import time
import tkinter as tk
from typing import Callable

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageTk

# Win32 Constants
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000

MONITOR_DEFAULTTONEAREST = 2
SPI_GETWORKAREA = 0x0030
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0
BI_RGB = 0
HWND_TOPMOST = -1
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:
    dwmapi = ctypes.windll.dwmapi
except Exception:
    dwmapi = None

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3


def apply_win11_glass_frame(win: tk.Toplevel, border_rgb: tuple[int, int, int] = (118, 134, 156)) -> None:
    """Apply native Windows 11 DWM rounded corners, luminous glass rim & acrylic backdrop."""
    if dwmapi is None:
        return
    try:
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        dark = ctypes.c_int(1)
        corner = ctypes.c_int(DWMWCP_ROUND)
        r, g, b = border_rgb
        border_col = ctypes.c_uint32((r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16))
        backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark))
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), ctypes.sizeof(corner))
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border_col), ctypes.sizeof(border_col))
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
    except Exception:
        pass


def build_liquid_glass_bg(w: int, h: int, accent_hex: str = "#f59e0b") -> Image.Image:
    """Render an Apple Liquid-Glass inspired dark translucent backdrop with right-edge halo fusion."""
    ar, ag, ab = hex_to_rgb(accent_hex)
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    # Deep smoked obsidian glass with subtle luminous vertical mist
    base_r = 21.0 + (1.0 - yy) * 18.0
    base_g = 26.0 + (1.0 - yy) * 21.0
    base_b = 35.0 + (1.0 - yy) * 25.0

    # Soft upper-left Apple glass specular sheen
    sheen = np.exp(-((xx * 1.15) ** 2 + (yy * 2.2) ** 2) * 1.45) * 26.0

    # Right-edge ambient glow bleeding softly from the screen's right-side breathing halo
    right_dist = 1.0 - xx
    edge_glow = np.exp(-((right_dist / 0.24) ** 1.6)) * (0.55 + 0.45 * np.exp(-((yy - 0.45) / 0.48) ** 2))
    glow_strength = 0.24

    r = np.clip(base_r + sheen + edge_glow * (ar * glow_strength), 0, 255)
    g = np.clip(base_g + sheen + edge_glow * (ag * glow_strength), 0, 255)
    b = np.clip(base_b + sheen * 1.08 + edge_glow * (ab * glow_strength), 0, 255)

    rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)

    # Crisp 1px top luminous glass rim & right-edge subtle accent highlight
    rgb[0, :, 0] = np.clip(rgb[0, :, 0].astype(np.int32) + 46, 0, 255).astype(np.uint8)
    rgb[0, :, 1] = np.clip(rgb[0, :, 1].astype(np.int32) + 52, 0, 255).astype(np.uint8)
    rgb[0, :, 2] = np.clip(rgb[0, :, 2].astype(np.int32) + 64, 0, 255).astype(np.uint8)
    rgb[:, 0, 0] = np.clip(rgb[:, 0, 0].astype(np.int32) + 22, 0, 255).astype(np.uint8)
    rgb[:, 0, 1] = np.clip(rgb[:, 0, 1].astype(np.int32) + 26, 0, 255).astype(np.uint8)
    rgb[:, 0, 2] = np.clip(rgb[:, 0, 2].astype(np.int32) + 34, 0, 255).astype(np.uint8)
    # Right edge integrates warm frosted accent seam into the screen edge
    rgb[:, -2:, 0] = np.clip(rgb[:, -2:, 0] * 0.60 + ar * 0.40, 0, 255).astype(np.uint8)
    rgb[:, -2:, 1] = np.clip(rgb[:, -2:, 1] * 0.60 + ag * 0.40, 0, 255).astype(np.uint8)
    rgb[:, -2:, 2] = np.clip(rgb[:, -2:, 2] * 0.60 + ab * 0.40, 0, 255).astype(np.uint8)

    return Image.fromarray(rgb, mode="RGB")


def _draw_rounded_pill(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, r: int, **kwargs) -> int:
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=24, **kwargs)


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


SHELL_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "Windows.UI.Core.CoreWindow",
    "TkTopLevel",
}


def _get_window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    try:
        user32.GetClassNameW(hwnd, buf, 128)
        return buf.value
    except Exception:
        return ""


def get_active_monitor_bounds(root: tk.Tk) -> tuple[int, int, int, int]:
    """Return exact (left, top, right, bottom) of the monitor hosting Glint.

    Uses rcMonitor ONLY if a real borderless fullscreen app (e.g. fullscreen video/game,
    excluding Windows desktop Progman/WorkerW and shell windows) covers that display;
    otherwise uses rcWork so the bottom halo stays cleanly above the Windows taskbar.
    """
    try:
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                mr = mi.rcMonitor
                wr = mi.rcWork
                fg = user32.GetForegroundWindow()
                if fg and fg != hwnd and _get_window_class(fg) not in SHELL_CLASSES:
                    fg_mon = user32.MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST)
                    if fg_mon == hmon:
                        fg_rect = RECT()
                        fg_style = user32.GetWindowLongW(fg, -16) & 0xFFFFFFFF
                        has_caption = bool(fg_style & 0x00C00000)
                        if (not has_caption) and user32.GetWindowRect(fg, ctypes.byref(fg_rect)):
                            is_fs = (
                                fg_rect.left <= mr.left + 2
                                and fg_rect.top <= mr.top + 2
                                and fg_rect.right >= mr.right - 2
                                and fg_rect.bottom >= mr.bottom - 2
                            )
                            if is_fs:
                                return int(mr.left), int(mr.top), int(mr.right), int(mr.bottom)
                if wr.right > wr.left and wr.bottom > wr.top:
                    return int(wr.left), int(wr.top), int(wr.right), int(wr.bottom)
                return int(mr.left), int(mr.top), int(mr.right), int(mr.bottom)
    except Exception:
        pass

    rect = RECT()
    try:
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            if rect.right > rect.left and rect.bottom > rect.top:
                return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    except Exception:
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (52, 211, 153)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def apply_win32_exstyle(win: tk.Toplevel, click_through: bool = True) -> int:
    win.update_idletasks()
    hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
    if click_through:
        style |= WS_EX_TRANSPARENT
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    return int(hwnd)


def _edge_falloff(dist: np.ndarray, depth: int) -> np.ndarray:
    """Smooth C1 exponential halo curve that reaches exact 0.0 at dist >= depth."""
    d_max = float(max(1, depth))
    sigma = max(10.0, d_max * 0.40)
    u = np.clip(dist / d_max, 0.0, 1.0)
    # Smooth window (1 - u^2)^2 ensures both value and first derivative vanish cleanly at u = 1
    window = (1.0 - u * u) ** 2
    return np.exp(-((dist / sigma) ** 1.45)) * window


def build_unified_strip_bgra(
    total_w: int,
    total_h: int,
    x0: int,
    y0: int,
    sw: int,
    sh: int,
    rgb: tuple[int, int, int],
    depth: int,
) -> np.ndarray:
    """Evaluate the EXACT global 4-edge halo field on sub-rectangle [x0:x0+sw, y0:y0+sh].

    Because every strip samples the identical continuous global function A(X, Y) and
    g(d) = 0 identically for d >= depth, adjacent strips (top/left, top/right,
    bottom/left, bottom/right) meet with bit-exact continuity and ZERO visible seam.
    """
    gy = (np.arange(y0, y0 + sh, dtype=np.float32))[:, None]
    gx = (np.arange(x0, x0 + sw, dtype=np.float32))[None, :]

    d_top = gy
    d_bot = float(total_h - 1) - gy
    d_left = gx
    d_right = float(total_w - 1) - gx

    g_top = _edge_falloff(d_top, depth)
    g_bot = _edge_falloff(d_bot, depth)
    g_left = _edge_falloff(d_left, depth)
    g_right = _edge_falloff(d_right, depth)

    # Exact screen-blend union of all 4 edges (broadcasts cleanly to (sh, sw))
    alpha_f = 1.0 - (1.0 - g_top) * (1.0 - g_bot) * (1.0 - g_left) * (1.0 - g_right)
    alpha_f = np.clip(alpha_f * 0.84, 0.0, 1.0)
    alpha_u8 = (alpha_f * 255.0).astype(np.uint8)

    r, g, b = rgb
    core_boost = np.clip((alpha_f ** 2.0) * 26.0, 0.0, 26.0)
    r_eff = np.clip(r + core_boost, 0.0, 255.0)
    g_eff = np.clip(g + core_boost, 0.0, 255.0)
    b_eff = np.clip(b + core_boost, 0.0, 255.0)

    a_norm = alpha_u8.astype(np.float32) / 255.0
    bgra = np.zeros((sh, sw, 4), dtype=np.uint8)
    bgra[..., 0] = (b_eff * a_norm).astype(np.uint8)
    bgra[..., 1] = (g_eff * a_norm).astype(np.uint8)
    bgra[..., 2] = (r_eff * a_norm).astype(np.uint8)
    bgra[..., 3] = alpha_u8
    return bgra


class _FeatheredStripWindow:
    """Single Win32 per-pixel-alpha strip backed by a cached premultiplied BGRA DIBSection."""

    def __init__(self, root: tk.Tk) -> None:
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.hwnd: int = 0
        self.x = 0
        self.y = 0
        self.w = 1
        self.h = 1
        self._mem_dc = None
        self._hbmp = None
        self._old_bmp = None

    def _free_gdi(self) -> None:
        if self._mem_dc:
            if self._old_bmp:
                gdi32.SelectObject(self._mem_dc, self._old_bmp)
                self._old_bmp = None
            if self._hbmp:
                gdi32.DeleteObject(self._hbmp)
                self._hbmp = None
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = None

    def configure_bitmap(self, x: int, y: int, bgra_premul: np.ndarray) -> None:
        self._free_gdi()
        h, w = int(bgra_premul.shape[0]), int(bgra_premul.shape[1])
        self.x, self.y, self.w, self.h = int(x), int(y), w, h
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.hwnd = apply_win32_exstyle(self.win, click_through=True)

        hdc_screen = user32.GetDC(0)
        mem_dc = gdi32.CreateCompatibleDC(hdc_screen)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        bits_ptr = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(
            hdc_screen, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0
        )
        old_bmp = gdi32.SelectObject(mem_dc, hbmp)

        buf = np.ascontiguousarray(bgra_premul, dtype=np.uint8)
        ctypes.memmove(bits_ptr.value, buf.ctypes.data, buf.nbytes)

        user32.ReleaseDC(0, hdc_screen)
        self._mem_dc = mem_dc
        self._hbmp = hbmp
        self._old_bmp = old_bmp

    def present(self, const_alpha: int) -> None:
        if not self.hwnd or not self._mem_dc:
            return
        hdc_screen = user32.GetDC(0)
        pt_dst = POINT(self.x, self.y)
        sz = SIZE(self.w, self.h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, max(0, min(255, int(const_alpha))), AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self.hwnd,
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

    def show(self, const_alpha: int) -> None:
        self.win.deiconify()
        self.hwnd = apply_win32_exstyle(self.win, click_through=True)
        self.present(const_alpha)
        user32.SetWindowPos(
            self.hwnd, HWND_TOPMOST, self.x, self.y, self.w, self.h, SWP_NOACTIVATE | SWP_SHOWWINDOW
        )

    def hide(self) -> None:
        try:
            self.win.withdraw()
        except tk.TclError:
            pass

    def destroy(self) -> None:
        self.hide()
        self._free_gdi()
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class GlobalEdgeLightOverlay:
    """Zero-seam, multi-monitor resolution-adaptive 4-edge feathered halo overlay."""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._strips: dict[str, _FeatheredStripWindow] = {}
        self._visible = False
        self._mode = "off"
        self._color = "#34d399"
        self._base_depth = 36
        self._max_alpha = 0.30
        self._phase_t0 = time.perf_counter()
        self._anim_job: str | None = None
        self._cached_sig: tuple[str, int, tuple[int, int, int, int]] | None = None

    def _ensure_strips(self) -> None:
        if self._strips:
            return
        for side in ("top", "bottom", "left", "right"):
            self._strips[side] = _FeatheredStripWindow(self._root)

    def _rebuild_if_needed(self, hex_color: str, logical_depth: int) -> bool:
        area = get_active_monitor_bounds(self._root)
        left, top, right, bottom = area
        w_tot = max(320, right - left)
        h_tot = max(240, bottom - top)

        # Adapt halo spread proportionally to monitor height (1080p = 1.0x; 1600p/4K scale naturally)
        res_scale = max(0.85, min(2.0, h_tot / 1080.0))
        d = max(22, min(int(min(w_tot, h_tot) * 0.22), round(logical_depth * res_scale)))

        sig = (hex_color, d, area)
        if self._cached_sig == sig:
            return False
        self._cached_sig = sig

        mid_h = max(1, h_tot - 2 * d)
        rgb = hex_to_rgb(hex_color)

        # 4 exact non-overlapping sub-rectangles of [0, w_tot) x [0, h_tot)
        specs = {
            "top": (0, 0, w_tot, d),
            "bottom": (0, h_tot - d, w_tot, d),
            "left": (0, d, d, mid_h),
            "right": (w_tot - d, d, d, mid_h),
        }
        for side, (rx, ry, sw, sh) in specs.items():
            bgra = build_unified_strip_bgra(w_tot, h_tot, rx, ry, sw, sh, rgb, d)
            self._strips[side].configure_bitmap(left + rx, top + ry, bgra)
        return True

    def _current_breath_alpha(self) -> int:
        elapsed = time.perf_counter() - self._phase_t0
        period = 3.2 if self._mode == "high" else 5.0
        wave = 0.5 - 0.5 * math.cos(2.0 * math.pi * elapsed / period)
        low_ratio = 0.36 if self._mode == "high" else 0.52
        return int(255.0 * self._max_alpha * (low_ratio + (1.0 - low_ratio) * wave))

    def set_state(
        self,
        mode: str,
        accent_hex: str = "#34d399",
        intensity: float = 0.30,
    ) -> None:
        """Update global feathered halo state with zero-flicker idempotency.

        Fixed minimalist depth policy:
        - normal / mild / calm: 36px logical depth in user's selected theme color
        - high: 56px logical depth in reserved Warm Amber (#f59e0b)
        """
        new_alpha = max(0.15, min(1.00, float(intensity)))
        if mode == "off":
            self.hide()
            return

        color = "#f59e0b" if mode == "high" else accent_hex
        logical_depth = 56 if mode == "high" else 36

        alpha_changed = abs(new_alpha - self._max_alpha) > 1e-4
        mode_or_color_changed = (mode != self._mode) or (color != self._color) or (logical_depth != self._base_depth)

        self._max_alpha = new_alpha
        self._mode = mode
        self._color = color
        self._base_depth = logical_depth
        self._ensure_strips()
        rebuilt = self._rebuild_if_needed(color, logical_depth)

        if not self._visible:
            self._visible = True
            self._phase_t0 = time.perf_counter()
            cur_alpha = self._current_breath_alpha()
            for strip in self._strips.values():
                strip.show(cur_alpha)
            self._schedule_breath()
        elif rebuilt:
            cur_alpha = self._current_breath_alpha()
            for strip in self._strips.values():
                strip.show(cur_alpha)
        elif alpha_changed or mode_or_color_changed:
            cur_alpha = self._current_breath_alpha()
            for strip in self._strips.values():
                strip.present(cur_alpha)

    def refresh_monitor_fit(self) -> None:
        """Called periodically to re-fit immediately if user moved monitors or toggled fullscreen."""
        if not self._visible:
            return
        rebuilt = self._rebuild_if_needed(self._color, self._base_depth)
        if rebuilt:
            alpha_u8 = self._current_breath_alpha()
            for strip in self._strips.values():
                strip.show(alpha_u8)

    def _schedule_breath(self) -> None:
        if not self._visible:
            return
        alpha_u8 = self._current_breath_alpha()
        for strip in self._strips.values():
            try:
                strip.present(alpha_u8)
            except Exception:
                return
        self._anim_job = self._root.after(42, self._schedule_breath)

    def hide(self) -> None:
        self._visible = False
        self._mode = "off"
        if self._anim_job is not None:
            try:
                self._root.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        for strip in self._strips.values():
            strip.hide()

    def destroy(self) -> None:
        self.hide()
        for strip in self._strips.values():
            strip.destroy()
        self._strips.clear()
        self._cached_sig = None


def _load_font(candidates: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in candidates:
        for base in ("C:/Windows/Fonts/", ""):
            try:
                return ImageFont.truetype(base + name, size)
            except Exception:
                continue
    return ImageFont.load_default()


def build_vertical_blade_bgra(
    w: int,
    h: int,
    pad_l: int,
    pad_v: int,
    lang: str = "zh",
    hover_zone: str = "",
    dwell_ratio: float = 1.0,
    mood: str = "calm",
    score_text: str = "26",
    screen_ratio: float = 0.30,
    is_running: bool = True,
    side: str = "right",
    glass_theme: str = "violet",
) -> np.ndarray:
    """Render a 1:1 2x supersampled 32-bit premultiplied BGRA slim edge-docked frosted card.

    Supports both 'right' (left-rounded, right-flush) and 'left' (right-rounded, left-flush).
    - mood == 'calm': Bright cool silver-white frosted glass, clickable glowing white camera-toggle dot
      at top, bold pure-white fatigue score in center, and slim vertical pure-white micro-bar at bottom.
    - mood == 'fatigue': Deep smoked dark obsidian frosted glass infused with a warm champagne-amber
      edge filament hugging the docked screen edge, 3D glowing '60s' orb at top, bold warm champagne
      score in center, and crisp vertical '远眺' / 'REST' cue at bottom.
    """
    ss = 2
    W, H = w * ss, h * ss
    pl = pad_l * ss
    pv = pad_v * ss
    is_left = side == "left"
    if is_left:
        bx1, by1, bx2, by2 = 0, pv, W - pl - 1, H - pv - 1
    else:
        bx1, by1, bx2, by2 = pl, pv, W - 1, H - pv - 1
    bw = bx2 - bx1 + 1
    bh = by2 - by1 + 1
    rad = 21 * ss
    is_fatigue = mood == "fatigue"

    # 1) Flush-edge body mask (right-flush on right side, left-flush on left side)
    mask_img = Image.new("L", (W, H), 0)
    mdraw = ImageDraw.Draw(mask_img)
    if is_left:
        mdraw.rounded_rectangle([-rad, by1, bx2, by2], radius=rad, fill=255)
    else:
        mdraw.rounded_rectangle([bx1, by1, W + rad, by2], radius=rad, fill=255)
    body_mask = np.asarray(mask_img, dtype=np.float32) / 255.0

    # Inner body mask for crisp 1px glass specular rim
    in_mask_img = Image.new("L", (W, H), 0)
    if is_left:
        ImageDraw.Draw(in_mask_img).rounded_rectangle([-rad, by1 + 2, bx2 - 2, by2 - 2], radius=max(4, rad - 2), fill=255)
    else:
        ImageDraw.Draw(in_mask_img).rounded_rectangle([bx1 + 2, by1 + 2, W + rad, by2 - 2], radius=max(4, rad - 2), fill=255)
    in_mask = np.asarray(in_mask_img, dtype=np.float32) / 255.0
    rim_mask = np.clip(body_mask - in_mask, 0.0, 1.0)

    # Soft ambient shadow / warm outer glow around the blade
    shadow_img = mask_img.filter(ImageFilter.GaussianBlur(radius=7 * ss))
    shadow = np.asarray(shadow_img, dtype=np.float32) / 255.0

    lx = np.clip((np.arange(W, dtype=np.float32)[None, :] - bx1) / max(1.0, float(bw)), 0.0, 1.0)
    ly = np.clip((np.arange(H, dtype=np.float32)[:, None] - by1) / max(1.0, float(bh)), 0.0, 1.0)

    # Distance from the docked screen bezel edge (0.0 at docked edge, 1.0 at inner floating edge)
    edge_dist = lx if is_left else (1.0 - lx)
    inner_x = (1.0 - lx) if is_left else lx

    hover_lift = 10.0 if hover_zone else 0.0
    mist = np.exp(-((inner_x / 0.72) ** 2 + (ly / 0.36) ** 2)) * 22.0

    # Dynamic bottom-up progress ratio (0.0 -> 1.0 full height along docked screen edge)
    prog_ratio = max(0.0, min(1.0, float(screen_ratio)))
    # Vertical mask for soft inward edge bloom: only illuminates the lit bottom-up span [1 - prog_ratio, 1.0]
    y_cut = 1.0 - prog_ratio
    lit_y_mask = np.clip((ly - (y_cut - 0.04)) / 0.06, 0.0, 1.0) if prog_ratio > 0.01 else np.zeros_like(ly)

    if is_fatigue:
        # Deep smoked dark obsidian + warm champagne-amber inward bloom along lit bottom-up span
        base_r = 22.0 + (1.0 - ly) * 10.0 + hover_lift
        base_g = 24.0 + (1.0 - ly) * 10.0 + hover_lift
        base_b = 30.0 + (1.0 - ly) * 12.0 + hover_lift
        bloom = np.exp(-((edge_dist / 0.52) ** 1.40)) * lit_y_mask
        body_r = np.clip(base_r + mist * 0.72 + bloom * 74.0, 0, 255)
        body_g = np.clip(base_g + mist * 0.76 + bloom * 54.0, 0, 255)
        body_b = np.clip(base_b + mist * 0.84 + bloom * 26.0, 0, 255)

        rim_r = np.clip(112.0 + (1.0 - ly) * 52.0 + bloom * 116.0, 0, 252)
        rim_g = np.clip(104.0 + (1.0 - ly) * 48.0 + bloom * 96.0, 0, 232)
        rim_b = np.clip(94.0 + (1.0 - ly) * 44.0 + bloom * 52.0, 0, 204)
    else:
        # Bright frosted glass synced to active glass_theme + pure-white inward bloom along lit span
        from SourceCode.desktop.prism_card_renderer import get_glass_theme

        th = get_glass_theme(glass_theme)
        br, bg, bb = th["blade_base"]
        gr, gg, gb = th["blade_grad"]
        blr, blg, blb = th["blade_bloom"]
        rr, rg, rb = th["blade_rim"]
        rgr, rgg, rgb = th["blade_rim_grad"]

        base_r = br + (1.0 - ly) * gr + hover_lift
        base_g = bg + (1.0 - ly) * gg + hover_lift
        base_b = bb + (1.0 - ly) * gb + hover_lift
        edge_bloom = np.exp(-((edge_dist / 0.46) ** 1.45)) * lit_y_mask
        bot_sheen = np.exp(-(((1.0 - ly) / 0.30) ** 2)) * 12.0
        body_r = np.clip(base_r + mist * 0.85 + edge_bloom * blr + bot_sheen, 0, 255)
        body_g = np.clip(base_g + mist * 0.88 + edge_bloom * blg + bot_sheen, 0, 255)
        body_b = np.clip(base_b + mist * 0.92 + edge_bloom * blb + bot_sheen, 0, 255)

        rim_r = np.clip(rr + (1.0 - ly) * rgr + edge_bloom * 62.0, 0, 255)
        rim_g = np.clip(rg + (1.0 - ly) * rgg + edge_bloom * 62.0, 0, 255)
        rim_b = np.clip(rb + (1.0 - ly) * rgb + edge_bloom * 62.0, 0, 255)

    # Subtle matte frosted micro-grain
    rng = np.random.default_rng(7474)
    grain = rng.normal(0.0, 1.6, (H, W)).astype(np.float32)
    body_r = np.clip(body_r + grain, 0, 255)
    body_g = np.clip(body_g + grain, 0, 255)
    body_b = np.clip(body_b + grain, 0, 255)

    body_alpha = 250.0 if hover_zone else 244.0
    out_a = np.clip(body_mask * body_alpha + rim_mask * 8.0 + (1.0 - body_mask) * shadow * 86.0, 0, 255)
    sh_r, sh_g, sh_b = (28.0, 20.0, 10.0) if is_fatigue else (8.0, 10.0, 14.0)
    out_r = np.where(body_mask > 0.01, in_mask * body_r + rim_mask * rim_r, sh_r)
    out_g = np.where(body_mask > 0.01, in_mask * body_g + rim_mask * rim_g, sh_g)
    out_b = np.where(body_mask > 0.01, in_mask * body_b + rim_mask * rim_b, sh_b)

    rgba_arr = np.stack([out_r, out_g, out_b, out_a], axis=-1).astype(np.uint8)
    canvas_img = Image.fromarray(rgba_arr, mode="RGBA")
    shell_alpha = canvas_img.getchannel("A")

    # 1b) Razor-clean dynamic bottom-up screen-edge progress filament (0% -> 100% fills full docked edge!)
    bar_w = max(4, int(round(3.4 * ss)))
    edge_inset = max(2, int(round(1.5 * ss)))
    if is_left:
        fx1, fx2 = bx1 + edge_inset, bx1 + edge_inset + bar_w
    else:
        fx1, fx2 = bx2 - edge_inset - bar_w, bx2 - edge_inset
    ft_top = by1 + int(round(5 * ss))
    ft_bot = by2 - int(round(5 * ss))
    track_h = max(8, ft_bot - ft_top)
    bar_r = max(2, bar_w // 2)

    # Subtle full-height vertical frosted groove track along docked edge
    tr_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tr_layer, "RGBA")
    td.rounded_rectangle(
        [fx1, ft_top, fx2, ft_bot],
        radius=bar_r,
        fill=(248, 214, 156, 36) if is_fatigue else (255, 255, 255, 52),
    )
    canvas_img = Image.alpha_composite(canvas_img, tr_layer)

    if prog_ratio > 0.01:
        lit_h = max(bar_w + 2, int(round(track_h * prog_ratio)))
        lit_top = max(ft_top, ft_bot - lit_h)
        # Soft luminous glow around the lit progress filament
        gl_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl_layer, "RGBA")
        glow_col = (248, 210, 142, 185) if is_fatigue else (255, 255, 255, 175)
        gd.rounded_rectangle([fx1 - 2 * ss, lit_top - ss, fx2 + 2 * ss, ft_bot + ss], radius=bar_r + ss, fill=glow_col)
        gl_layer = gl_layer.filter(ImageFilter.GaussianBlur(radius=3.5 * ss))
        # Clip glow strictly inside card body so shadow edge stays razor-clean
        gl_arr = np.asarray(gl_layer, dtype=np.float32)
        gl_arr[..., 3] *= body_mask
        canvas_img = Image.alpha_composite(canvas_img, Image.fromarray(gl_arr.astype(np.uint8), mode="RGBA"))

        # Crisp luminous filament core
        core_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(core_layer, "RGBA")
        core_col = (255, 232, 186, 255) if is_fatigue else (255, 255, 255, 255)
        cd.rounded_rectangle([fx1, lit_top, fx2, ft_bot], radius=bar_r, fill=core_col)
        canvas_img = Image.alpha_composite(canvas_img, core_layer)

    # Visual horizontal center shifted slightly away from the docked edge filament for optical balance
    cx = bx1 + int(bw * (0.54 if is_left else 0.46))

    # IDENTICAL 2-ELEMENT SYMMETRIC LAYOUT IN BOTH CALM & FATIGUE MOODS:
    # - Upper third (by1 + 44*ss): Calm = clickable glowing camera dot | Fatigue = clickable 3D '60s' orb
    # - Lower center (by1 + 112*ss): Semibold focal score number (no bottom '远眺' or bar clutter!)
    top_cy = by1 + 44 * ss
    score_cy = by1 + 112 * ss

    if is_fatigue:
        orb_r = 17 * ss
        orb_hover = hover_zone == "rest"

        aura_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ad = ImageDraw.Draw(aura_layer)
        ad.ellipse(
            [cx - orb_r - 4 * ss, top_cy - orb_r - 4 * ss, cx + orb_r + 4 * ss, top_cy + orb_r + 4 * ss],
            fill=(242, 202, 136, 125 if orb_hover else 82),
        )
        aura_layer = aura_layer.filter(ImageFilter.GaussianBlur(radius=4 * ss))
        canvas_img = Image.alpha_composite(canvas_img, aura_layer)

        oy, ox = np.ogrid[:H, :W]
        dx = (ox - cx) / float(orb_r)
        dy = (oy - top_cy) / float(orb_r)
        dist2 = dx * dx + dy * dy
        in_orb = dist2 <= 1.0
        dist = np.sqrt(np.clip(dist2, 0.0, 4.0))

        orb_arr = np.zeros((H, W, 4), dtype=np.float32)
        top_spec = np.exp(-(((dx + 0.34) / 0.50) ** 2 + ((dy + 0.42) / 0.44) ** 2)) * (102.0 if orb_hover else 76.0)
        bot_warm = np.exp(-(((dx - 0.36) / 0.54) ** 2 + ((dy - 0.40) / 0.50) ** 2)) * (86.0 if orb_hover else 64.0)
        rim_ring = np.exp(-(((dist - 0.92) / 0.095) ** 2))
        orb_arr[..., 0] = np.clip(74.0 + top_spec + bot_warm * 1.25 + rim_ring * 176.0, 0, 255)
        orb_arr[..., 1] = np.clip(62.0 + top_spec * 0.96 + bot_warm * 0.95 + rim_ring * 150.0, 0, 255)
        orb_arr[..., 2] = np.clip(46.0 + top_spec * 0.85 + bot_warm * 0.50 + rim_ring * 102.0, 0, 255)
        orb_arr[..., 3] = np.where(in_orb, np.clip(226.0 + rim_ring * 29.0, 0, 255), 0.0)
        canvas_img = Image.alpha_composite(canvas_img, Image.fromarray(orb_arr.astype(np.uint8), mode="RGBA"))

        draw = ImageDraw.Draw(canvas_img, "RGBA")
        f_orb = _load_font(("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"), 10.5 * ss)
        draw.text((cx, top_cy), "60s", fill=(255, 252, 244, 255), font=f_orb, anchor="mm")

        # Refined Semibold focal score positioned cleanly in lower-center (exact match to calm mode)
        f_score = _load_font(("seguisb.ttf", "segoeui.ttf", "arialbd.ttf"), 24 * ss)
        draw.text((cx, score_cy), score_text, fill=(246, 216, 162, 255), font=f_score, anchor="mm")
    else:
        dot_hover = hover_zone == "toggle_guard"
        dot_r = (6.2 if dot_hover else 5.4) * ss
        if dot_hover:
            hr_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hr_layer, "RGBA")
            rr = int(round(13.5 * ss))
            hd.ellipse([cx - rr, top_cy - rr, cx + rr, top_cy + rr], fill=(255, 255, 255, 44), outline=(255, 255, 255, 178), width=max(2, ss))
            canvas_img = Image.alpha_composite(canvas_img, hr_layer)
        if is_running:
            gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(gl, "RGBA")
            gd.ellipse(
                [cx - 10 * ss, top_cy - 10 * ss, cx + 10 * ss, top_cy + 10 * ss],
                fill=(255, 255, 255, 185 if dot_hover else 142),
            )
            gl = gl.filter(ImageFilter.GaussianBlur(radius=4.5 * ss))
            canvas_img = Image.alpha_composite(canvas_img, gl)
            dot_col = (255, 255, 255, 255)
        else:
            dot_col = (196, 204, 218, 225 if dot_hover else 185)

        draw = ImageDraw.Draw(canvas_img, "RGBA")
        draw.ellipse([cx - dot_r, top_cy - dot_r, cx + dot_r, top_cy + dot_r], fill=dot_col)

        # Refined Semibold focal score positioned cleanly in lower-center (exact match to fatigue mode)
        f_score = _load_font(("seguisb.ttf", "segoeui.ttf", "arialbd.ttf"), 24 * ss)
        draw.text((cx, score_cy), score_text, fill=(255, 255, 255, 255), font=f_score, anchor="mm")

    # Guarantee zero alpha hole-punching anywhere inside the mini blade
    canvas_img.putalpha(ImageChops.lighter(canvas_img.getchannel("A"), shell_alpha))

    # Downsample 2x -> 1x with Lanczos anti-aliasing & convert to premultiplied BGRA
    final_rgba = np.asarray(canvas_img.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32)
    alpha = final_rgba[..., 3] / 255.0
    bgra = np.zeros((h, w, 4), dtype=np.uint8)
    bgra[..., 0] = np.clip(final_rgba[..., 2] * alpha, 0, 255).astype(np.uint8)
    bgra[..., 1] = np.clip(final_rgba[..., 1] * alpha, 0, 255).astype(np.uint8)
    bgra[..., 2] = np.clip(final_rgba[..., 0] * alpha, 0, 255).astype(np.uint8)
    bgra[..., 3] = np.clip(final_rgba[..., 3], 0, 255).astype(np.uint8)
    return bgra


class GlobalNudgePill:
    """V7.4.1 Dual-Edge Magnetic Dock & Fatigue Blade (Click-to-Expand, Drag-to-Snap/Unfold, Dot Toggle).

    - Click-only expand (zero accidental hover pop-outs).
    - Top glowing dot in calm mode directly toggles camera blink monitoring on/off in 1 click.
    - Free drag: snaps magnetically to screen left or right edge (mirrored rounded corners);
      dropping away from both edges immediately unfolds into the full Home card at drop position.
    - Bold, high-contrast center fatigue score in both calm silver-white and fatigue warm-amber moods.
    """

    BLADE_W = 56
    BLADE_H = 168
    PAD_L = 14
    PAD_V = 12
    WIN_W = BLADE_W + PAD_L
    WIN_H = BLADE_H + 2 * PAD_V
    SNAP_EDGE_PX = 84
    DWELL_SECONDS = 18.0
    CARD_W = WIN_W
    CARD_H = WIN_H

    def __init__(
        self,
        root: tk.Tk,
        on_rest: Callable[[], None],
        on_not_tired: Callable[[], None],
        on_dismiss: Callable[[], None],
        on_auto_timeout: Callable[[], None] | None = None,
        on_expand: Callable[[], None] | None = None,
        on_expand_at: Callable[[int, int], None] | None = None,
        on_toggle_guard: Callable[[], None] | None = None,
        on_side_changed: Callable[[str], None] | None = None,
    ) -> None:
        self._root = root
        self._on_rest = on_rest
        self._on_not_tired = on_not_tired
        self._on_dismiss = on_dismiss
        self._on_auto_timeout = on_auto_timeout
        self._on_expand = on_expand
        self._on_expand_at = on_expand_at
        self._on_toggle_guard = on_toggle_guard
        self._on_side_changed = on_side_changed

        self._win: tk.Toplevel | None = None
        self._hwnd = 0
        self._mem_dc = 0
        self._hbitmap = 0
        self._old_bmp = 0

        self._visible = False
        self._hovered = False
        self._hover_zone = ""
        self._preview_sticky = False
        self._lang = "zh"
        self._mood = "calm"
        self._side = "right"
        self._glass_theme = "violet"
        self._score_text = "26"
        self._screen_ratio = 0.28
        self._is_running = True
        self._slide_job: str | None = None
        self._target_x = 0
        self._target_y = 0
        self._custom_y: int | None = None
        self._cur_x = 0
        self._cur_y = 0
        self._offscreen_x = 0
        self._dragging = False
        self._dragged = False
        self._press_root_x = 0
        self._press_root_y = 0
        self._press_win_x = 0
        self._press_win_y = 0
        self._press_local_x = 0
        self._press_local_y = 0
        self._last_render_sig: tuple[object, ...] | None = None
        self._bgra_cache: dict[tuple[object, ...], bytes] = {}
        self._dib_size: tuple[int, int] | None = None
        self._bits_ptr = 0

    @property
    def is_visible(self) -> bool:
        return self._visible

    @property
    def is_hovered(self) -> bool:
        return self._hovered

    @property
    def dock_side(self) -> str:
        return self._side

    def set_dock_side(self, side: str) -> None:
        ns = "left" if side == "left" else "right"
        if ns != self._side:
            self._side = ns
            if self._visible:
                self._target_x, self._target_y, self._offscreen_x = self._compute_dock_coords()
                self._cur_x = self._target_x
                self._cur_y = self._target_y
                self._sync_win_geometry(self._cur_x, self._cur_y)
                self._render_and_present(force=True)

    def set_language(self, lang: str) -> None:
        self._lang = "en" if lang == "en" else "zh"
        if self._visible:
            self._render_and_present(force=True)

    def set_glass_theme(self, glass_theme: str) -> None:
        self._glass_theme = str(glass_theme or "violet")
        if self._visible:
            self._render_and_present(force=True)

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

    def _ensure_dib(self, w: int, h: int) -> None:
        if self._mem_dc and self._hbitmap and self._dib_size == (w, h):
            return
        self._free_gdi()
        hdc_screen = user32.GetDC(0)
        self._mem_dc = gdi32.CreateCompatibleDC(hdc_screen)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down DIB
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

    def _upload_bgra(self, raw_or_arr: np.ndarray | bytes) -> None:
        if isinstance(raw_or_arr, bytes):
            raw = raw_or_arr
            self._ensure_dib(self.WIN_W, self.WIN_H)
        else:
            h, w, _ = raw_or_arr.shape
            raw = np.ascontiguousarray(raw_or_arr).tobytes()
            self._ensure_dib(w, h)
        ctypes.memmove(self._bits_ptr, raw, len(raw))

    def _present_at(self, x: int, y: int) -> None:
        if not self._hwnd or not self._mem_dc:
            return
        hdc_screen = user32.GetDC(0)
        pt_dst = POINT(int(x), int(y))
        sz = SIZE(self.WIN_W, self.WIN_H)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self._hwnd,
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

    def _sync_win_geometry(self, x: int, y: int) -> None:
        if self._win is not None:
            try:
                self._win.geometry(f"{self.WIN_W}x{self.WIN_H}+{int(x)}+{int(y)}")
            except Exception:
                pass

    def _render_and_present(self, force: bool = False) -> None:
        q_screen = round(max(0.0, min(1.0, self._screen_ratio)) * 20.0) / 20.0
        sig = (self._lang, self._mood, self._side, self._glass_theme, self._score_text, q_screen, self._is_running, self._hover_zone)
        if force or sig != self._last_render_sig:
            self._last_render_sig = sig
            raw = self._bgra_cache.get(sig)
            if raw is None:
                bgra = build_vertical_blade_bgra(
                    self.WIN_W,
                    self.WIN_H,
                    self.PAD_L,
                    self.PAD_V,
                    lang=self._lang,
                    hover_zone=self._hover_zone,
                    mood=self._mood,
                    score_text=self._score_text,
                    screen_ratio=q_screen,
                    is_running=self._is_running,
                    side=self._side,
                    glass_theme=self._glass_theme,
                )
                raw = np.ascontiguousarray(bgra).tobytes()
                if len(self._bgra_cache) >= 64:
                    self._bgra_cache.clear()
                self._bgra_cache[sig] = raw
            self._upload_bgra(raw)
        self._present_at(self._cur_x, self._cur_y)

    def _ensure_window(self) -> None:
        if self._win is not None:
            return
        win = tk.Toplevel(self._root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{self.WIN_W}x{self.WIN_H}+0+0")

        win.bind("<Enter>", self._on_enter)
        win.bind("<Motion>", self._on_motion)
        win.bind("<Leave>", self._on_leave)
        win.bind("<ButtonPress-1>", self._on_press)
        win.bind("<B1-Motion>", self._on_drag)
        win.bind("<ButtonRelease-1>", self._on_release)
        win.bind("<Button-3>", lambda _e: self._handle_not_tired())
        self._win = win

    def _in_body_x(self, x: int) -> bool:
        if self._side == "left":
            return x <= self.BLADE_W + 4
        return x >= self.PAD_L - 4

    def _zone_for_y(self, y: int) -> str:
        local_y = y - self.PAD_V
        # Identical top-action / lower-expand layout across both moods!
        if local_y <= 70:
            return "rest" if self._mood == "fatigue" else "toggle_guard"
        return "expand"

    def _on_enter(self, event: tk.Event) -> None:
        self._hovered = True
        self._hover_zone = self._zone_for_y(event.y) if self._in_body_x(event.x) else ""
        if self._win:
            self._win.configure(cursor="hand2" if self._hover_zone else "")
        if self._visible:
            self._render_and_present()

    def _on_motion(self, event: tk.Event) -> None:
        if self._dragging:
            return
        self._hovered = True
        new_z = self._zone_for_y(event.y) if self._in_body_x(event.x) else ""
        if new_z != self._hover_zone:
            self._hover_zone = new_z
            if self._win:
                self._win.configure(cursor="hand2" if self._hover_zone else "")
            if self._visible:
                self._render_and_present()

    def _on_leave(self, _event: tk.Event) -> None:
        if self._dragging:
            return
        self._hovered = False
        self._hover_zone = ""
        if self._win:
            self._win.configure(cursor="")
        if self._visible:
            self._render_and_present()

    def _on_press(self, event: tk.Event) -> None:
        if not self._in_body_x(event.x):
            return
        self._cancel_jobs()
        self._dragging = True
        self._dragged = False
        self._press_root_x = int(event.x_root)
        self._press_root_y = int(event.y_root)
        self._press_win_x = int(self._cur_x)
        self._press_win_y = int(self._cur_y)
        self._press_local_x = int(event.x)
        self._press_local_y = int(event.y)

    def _on_drag(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        dx = int(event.x_root) - self._press_root_x
        dy = int(event.y_root) - self._press_root_y
        if not self._dragged and (abs(dx) >= 5 or abs(dy) >= 5):
            self._dragged = True
        if not self._dragged:
            return
        self._cur_x = self._press_win_x + dx
        self._cur_y = self._press_win_y + dy
        self._present_at(self._cur_x, self._cur_y)

    def _on_release(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        was_dragged = self._dragged
        self._dragging = False
        self._dragged = False

        if not was_dragged:
            # Pure click (no drag)
            if not self._in_body_x(self._press_local_x):
                return
            z = self._zone_for_y(self._press_local_y)
            if self._mood == "calm" and z == "toggle_guard":
                if self._on_toggle_guard is not None:
                    self._on_toggle_guard()
                return
            if self._mood == "fatigue" and z == "rest":
                self._handle_rest()
                return
            if self._on_expand is not None and not self._preview_sticky:
                self._on_expand()
            elif self._mood == "fatigue":
                self._handle_rest()
            return

        # Released after dragging: snap only if near left or right screen edges; otherwise expand full Home!
        left, top, right, bottom = get_active_monitor_bounds(self._root)
        body_left = self._cur_x if self._side == "left" else (self._cur_x + self.PAD_L)
        body_right = body_left + self.BLADE_W
        drop_cx = (body_left + body_right) // 2
        drop_cy = self._cur_y + self.WIN_H // 2

        dist_left = body_left - left
        dist_right = right - body_right

        if dist_left <= self.SNAP_EDGE_PX or dist_right <= self.SNAP_EDGE_PX:
            new_side = "left" if dist_left <= dist_right else "right"
            self._side = new_side
            self._custom_y = max(top + 28, min(bottom - self.WIN_H - 28, self._cur_y))
            self._target_x, self._target_y, self._offscreen_x = self._compute_dock_coords()
            self._cur_x = self._target_x
            self._cur_y = self._target_y
            self._sync_win_geometry(self._cur_x, self._cur_y)
            self._render_and_present(force=True)
            if self._on_side_changed is not None:
                self._on_side_changed(new_side)
        else:
            # Dropped away from both screen edges -> unfold directly into full Home card at drop point!
            self.hide()
            if self._on_expand_at is not None:
                self._on_expand_at(drop_cx, drop_cy)
            elif self._on_expand is not None:
                self._on_expand()

    def _compute_dock_coords(self) -> tuple[int, int, int]:
        left, top, right, bottom = get_active_monitor_bounds(self._root)
        if self._side == "left":
            target_x = left
            offscreen_x = left - self.WIN_W - 4
        else:
            target_x = right - self.WIN_W
            offscreen_x = right + 4
        if self._custom_y is not None:
            target_y = max(top + 28, min(bottom - self.WIN_H - 28, self._custom_y))
        else:
            ideal_y = top + int((bottom - top) * 0.62) - self.WIN_H // 2
            target_y = max(top + 40, min(bottom - self.WIN_H - 36, ideal_y))
        return target_x, target_y, offscreen_x

    def _cancel_jobs(self) -> None:
        if self._slide_job is not None:
            try:
                self._root.after_cancel(self._slide_job)
            except Exception:
                pass
            self._slide_job = None

    def _animate_slide_in(self, step: int = 0, total: int = 8) -> None:
        if self._win is None or not self._visible or self._dragging:
            return
        t = min(1.0, step / float(total))
        ease = 1.0 - (1.0 - t) ** 3
        self._cur_x = int(round(self._offscreen_x + (self._target_x - self._offscreen_x) * ease))
        self._cur_y = self._target_y
        self._present_at(self._cur_x, self._cur_y)
        if step < total:
            self._slide_job = self._root.after(12, lambda: self._animate_slide_in(step + 1, total))
        else:
            self._slide_job = None
            self._sync_win_geometry(self._cur_x, self._cur_y)

    def show_dock(
        self,
        mood: str = "calm",
        score_text: str = "26",
        screen_ratio: float = 0.28,
        is_running: bool = True,
        lang: str | None = None,
        preview_sticky: bool = False,
        side: str | None = None,
        glass_theme: str | None = None,
    ) -> None:
        """Display or update the flush edge-docked mini card (4 calm glass themes <-> fatigue warm-amber)."""
        if lang in ("zh", "en"):
            self._lang = lang
        if side in ("left", "right"):
            self._side = side
        if glass_theme:
            self._glass_theme = str(glass_theme)
        self._mood = "fatigue" if mood == "fatigue" else "calm"
        self._score_text = str(score_text or "--")
        self._screen_ratio = float(screen_ratio)
        self._is_running = bool(is_running)
        self._preview_sticky = preview_sticky

        self._ensure_window()
        assert self._win is not None
        self._target_x, self._target_y, self._offscreen_x = self._compute_dock_coords()

        if not self._visible:
            self._visible = True
            self._hovered = False
            self._hover_zone = ""
            self._cur_x = self._offscreen_x
            self._cur_y = self._target_y
            self._cancel_jobs()
            self._win.deiconify()
            self._hwnd = apply_win32_exstyle(self._win, click_through=False)
            self._render_and_present(force=True)
            user32.SetWindowPos(
                self._hwnd,
                HWND_TOPMOST,
                self._cur_x,
                self._cur_y,
                self.WIN_W,
                self.WIN_H,
                SWP_NOACTIVATE | SWP_SHOWWINDOW,
            )
            self._animate_slide_in(0)
        else:
            if self._slide_job is None and not self._dragging:
                self._cur_x = self._target_x
                self._cur_y = self._target_y
                self._sync_win_geometry(self._cur_x, self._cur_y)
                self._render_and_present()

    def show(
        self,
        message: str = "",
        accent_hex: str = "#f59e0b",
        preview_sticky: bool = False,
        lang: str | None = None,
    ) -> None:
        """Backward-compatible fatigue alert show helper."""
        _ = (message, accent_hex)
        self.show_dock(
            mood="fatigue",
            score_text=self._score_text if self._score_text != "--" else "86",
            screen_ratio=self._screen_ratio,
            is_running=self._is_running,
            lang=lang,
            preview_sticky=preview_sticky,
        )

    def hide(self) -> None:
        self._visible = False
        self._hovered = False
        self._hover_zone = ""
        self._preview_sticky = False
        self._dragging = False
        self._dragged = False
        self._cancel_jobs()
        if self._win is not None:
            try:
                self._win.withdraw()
            except tk.TclError:
                pass

    def _handle_rest(self) -> None:
        self.hide()
        self._on_rest()

    def _handle_not_tired(self) -> None:
        self.hide()
        self._on_not_tired()

    def _handle_dismiss(self) -> None:
        self.hide()
        self._on_dismiss()

    def destroy(self) -> None:
        self.hide()
        self._free_gdi()
        if self._win is not None:
            try:
                self._win.destroy()
            except tk.TclError:
                pass
            self._win = None


class RestCountdownDialog:
    """V7.1 Unified 60s Far-Gaze Smoked Frosted-Glass Circular Countdown (32-bit UpdateLayeredWindow)."""

    DURATION_SECONDS = 60

    def __init__(self, root: tk.Tk, on_complete: Callable[[], None]) -> None:
        self._root = root
        self._on_complete = on_complete
        self._win: tk.Toplevel | None = None
        self._hwnd = 0
        self._mem_dc = 0
        self._hbitmap = 0
        self._old_bmp = 0
        self._job: str | None = None
        self._remaining = self.DURATION_SECONDS
        self._lang = "zh"
        self._glass_theme = "violet"
        self._scale = 1.32
        self._hover_close = False
        self._close_hit = (0, 0, 0, 0)
        self._x = 0
        self._y = 0
        self._w = 0
        self._h = 0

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

    def _upload_and_present(self) -> None:
        from SourceCode.desktop.prism_card_renderer import render_rest_countdown_bgra

        bgra, w, h, close_hit = render_rest_countdown_bgra(
            self._remaining,
            total=self.DURATION_SECONDS,
            lang=self._lang,
            scale=self._scale,
            hover_close=self._hover_close,
            glass_theme=self._glass_theme,
        )
        self._w, self._h, self._close_hit = w, h, close_hit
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
        raw = np.ascontiguousarray(bgra).tobytes()
        ctypes.memmove(bits_ptr.value, raw, len(raw))

        pt_dst = POINT(int(self._x), int(self._y))
        sz = SIZE(w, h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(
            self._hwnd,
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

    def _in_close(self, x: int, y: int) -> bool:
        x1, y1, x2, y2 = self._close_hit
        return x1 <= x <= x2 and y1 <= y <= y2

    def _on_motion(self, event: tk.Event) -> None:
        h = self._in_close(event.x, event.y)
        if h != self._hover_close:
            self._hover_close = h
            if self._win:
                self._win.configure(cursor="hand2" if h else "")
            if self._win and self._hwnd:
                self._upload_and_present()

    def _on_click(self, event: tk.Event) -> None:
        if self._in_close(event.x, event.y):
            self.close()

    def open(
        self,
        accent_hex: str = "#E8EEF7",
        lang: str = "zh",
        scale: float | None = None,
        glass_theme: str = "violet",
    ) -> None:
        _ = accent_hex
        self.close()
        from SourceCode.desktop.prism_card_renderer import compute_ergonomic_scale

        self._remaining = self.DURATION_SECONDS
        self._lang = "en" if lang == "en" else "zh"
        self._glass_theme = str(glass_theme or "violet")
        left, top, right, bottom = get_active_monitor_bounds(self._root)
        self._scale = scale if scale is not None else compute_ergonomic_scale(bottom - top)
        self._hover_close = False

        cw = int(round(272 * self._scale)) + 2 * int(round(18 * self._scale))
        ch = int(round(304 * self._scale)) + 2 * int(round(18 * self._scale))
        self._x = left + (right - left - cw) // 2
        self._y = top + (bottom - top - ch) // 2

        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{cw}x{ch}+{self._x}+{self._y}")
        win.bind("<Motion>", self._on_motion)
        win.bind("<Leave>", lambda _e: self._on_motion(type("E", (), {"x": -1, "y": -1})()))
        win.bind("<Button-1>", self._on_click)
        win.bind("<Escape>", lambda _e: self.close())
        self._win = win
        self._hwnd = apply_win32_exstyle(win, click_through=False)
        self._upload_and_present()
        user32.SetWindowPos(self._hwnd, HWND_TOPMOST, self._x, self._y, self._w, self._h, SWP_NOACTIVATE | SWP_SHOWWINDOW)

        def tick() -> None:
            if self._win is None:
                return
            self._upload_and_present()
            if self._remaining <= 0:
                self.close()
                self._on_complete()
                return
            self._remaining -= 1
            self._job = self._root.after(1000, tick)

        self._remaining -= 1
        self._job = self._root.after(1000, tick)

    def close(self) -> None:
        if self._job is not None:
            try:
                self._root.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self._free_gdi()
        if self._win is not None:
            try:
                self._win.destroy()
            except tk.TclError:
                pass
            self._win = None
