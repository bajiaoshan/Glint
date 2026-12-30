"""Glint V6.0 — Unified Smoked Frosted-Glass Prism UI Primitives (Windows 11).

Pure monochrome pearlescent frosted-glass light & shadow aesthetic:
- No loud color themes; unified smoked glass surfaces, luminous silver-pearl specular
  rims, soft mist refraction, horizontal glowing capsule meters, and Apple pill switches.
- Native Win11 DWM rounded corners & frosted window rim.
"""

from __future__ import annotations

import ctypes
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageTk
import tkinter as tk

try:
    _user32 = ctypes.windll.user32
    _dwmapi = ctypes.windll.dwmapi
except Exception:
    _user32 = None
    _dwmapi = None

# Unified Smoked Frosted-Glass Prism Palette (Monochrome Pearl + Deep Smoked Glass)
BG_WINDOW = "#14171D"      # Deep smoked studio glass shell
BG_RAIL = "#101318"        # Slightly deeper frosted header / nav base
BG_CARD_BODY = "#1C212B"   # Translucent smoked glass card interior
BG_CARD_HOVER = "#232936"  # Softly illuminated frosted glass hover
BORDER_HAIRLINE = "#2C3342"
PEARL_ACCENT = "#E8EEF7"   # Pure luminous pearl white-silver accent
PEARL_SOFT = "#2B3240"     # Translucent pearlescent highlight tint
PEARL_FG = "#0E1117"       # Crisp obsidian ink on pearl pills
CHAMPAGNE = "#E5C07B"      # Restrained warm champagne for high-fatigue alerts
TEXT_PRI = "#F3F6FB"
TEXT_SEC = "#9EA8B8"
TEXT_MUT = "#6E788A"

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    s = hex_color.lstrip("#")
    if len(s) != 6:
        return (232, 238, 247)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def apply_win11_rounded_window(win: tk.Tk | tk.Toplevel, border_rgb: tuple[int, int, int] = (118, 128, 146)) -> None:
    """Apply native Win11 hardware rounded corners, dark shadow & frosted silver glass rim."""
    if _dwmapi is None or _user32 is None:
        return
    try:
        win.update_idletasks()
        hwnd = _user32.GetParent(win.winfo_id()) or win.winfo_id()
        dark = ctypes.c_int(1)
        corner = ctypes.c_int(DWMWCP_ROUND)
        r, g, b = border_rgb
        border_col = ctypes.c_uint32((r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16))
        backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark))
        _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), ctypes.sizeof(corner))
        _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border_col), ctypes.sizeof(border_col))
        _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
    except Exception:
        pass


def _render_frosted_card_image(
    w: int,
    h: int,
    radius: int,
    outer_bg: str,
    fill_hex: str,
    hovered: bool = False,
    hero: bool = False,
) -> Image.Image:
    """Render a 2x supersampled smoked frosted-glass card with Apple specular top/edge refraction."""
    w = max(24, int(w))
    h = max(24, int(h))
    ss = 2
    W, H = w * ss, h * ss
    R = min(radius * ss, min(W, H) // 2 - 2)

    or_, og, ob = hex_to_rgb(outer_bg)
    fr, fg, fb = hex_to_rgb(fill_hex)

    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]

    # Keep interior body seamlessly matched to fill_hex while illuminating top & corner glass rims
    top_sheen = np.exp(-((yy / 0.14) ** 1.6)) * (15.0 if hero else 9.0)
    corner_refract = (
        np.exp(-(((xx - 0.12) / 0.28) ** 2 + (yy / 0.24) ** 2)) * (12.0 if hero else 6.0)
        + np.exp(-(((xx - 0.88) / 0.28) ** 2 + ((1.0 - yy) / 0.24) ** 2)) * (9.0 if hero else 5.0)
    )

    r_arr = np.full((H, W), float(fr), dtype=np.float32) + top_sheen + corner_refract
    g_arr = np.full((H, W), float(fg), dtype=np.float32) + top_sheen * 1.03 + corner_refract * 1.02
    b_arr = np.full((H, W), float(fb), dtype=np.float32) + top_sheen * 1.08 + corner_refract * 1.06

    outer_mask_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(outer_mask_img).rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=255)
    inner_mask_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(inner_mask_img).rounded_rectangle([2, 2, W - 3, H - 3], radius=max(2, R - 2), fill=255)

    m_out = np.asarray(outer_mask_img, dtype=np.float32) / 255.0
    m_in = np.asarray(inner_mask_img, dtype=np.float32) / 255.0
    m_border = np.clip(m_out - m_in, 0.0, 1.0)

    # Luminous Apple glass specular rim: brighter pearlescent silver along top & left corners
    spec = (
        (1.0 - yy) * 0.65
        + np.exp(-(((xx - 0.22) / 0.25) ** 2 + (yy / 0.18) ** 2)) * 0.55
        + np.exp(-(((xx - 0.78) / 0.25) ** 2 + ((1.0 - yy) / 0.18) ** 2)) * 0.35
        + (0.30 if hovered else 0.0)
    )
    rim_r = np.clip(58.0 + spec * 76.0, 0, 228)
    rim_g = np.clip(64.0 + spec * 80.0, 0, 232)
    rim_b = np.clip(76.0 + spec * 86.0, 0, 242)

    out_r = m_in * r_arr + m_border * rim_r + (1.0 - m_out) * float(or_)
    out_g = m_in * g_arr + m_border * rim_g + (1.0 - m_out) * float(og)
    out_b = m_in * b_arr + m_border * rim_b + (1.0 - m_out) * float(ob)

    rgb = np.stack([np.clip(out_r, 0, 255), np.clip(out_g, 0, 255), np.clip(out_b, 0, 255)], axis=-1).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB").resize((w, h), Image.Resampling.LANCZOS)


class RoundedGlassCard(tk.Frame):
    """Unified smoked frosted-glass rounded card with specular pearlescent rim."""

    def __init__(
        self,
        parent: tk.Widget,
        outer_bg: str = BG_WINDOW,
        fill_hex: str = BG_CARD_BODY,
        hover_hex: str = BG_CARD_HOVER,
        radius: int = 16,
        padx: int = 14,
        pady: int = 11,
        hero: bool = False,
        cursor: str = "",
    ) -> None:
        super().__init__(parent, bg=outer_bg, highlightthickness=0, bd=0)
        self._outer_bg = outer_bg
        self._fill_hex = fill_hex
        self._hover_hex = hover_hex
        self._radius = radius
        self._hero = hero
        self._hovered = False
        self._photo: ImageTk.PhotoImage | None = None
        self._last_sig: tuple[Any, ...] | None = None

        self._bg_canvas = tk.Canvas(self, bg=outer_bg, highlightthickness=0, bd=0, cursor=cursor)
        self._bg_canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._bg_item: int | None = None

        self.body = tk.Frame(self, bg=fill_hex, highlightthickness=0, bd=0, cursor=cursor)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)

        self.bind("<Configure>", self._on_configure)

    def _on_configure(self, event: tk.Event) -> None:
        self._redraw(event.width, event.height)

    def _redraw(self, w: int | None = None, h: int | None = None) -> None:
        w = w if w is not None else self.winfo_width()
        h = h if h is not None else self.winfo_height()
        if w < 20 or h < 20:
            return
        cur_fill = self._hover_hex if self._hovered else self._fill_hex
        sig = (w, h, cur_fill, self._hovered, self._hero, self._radius)
        if sig == self._last_sig:
            return
        self._last_sig = sig
        img = _render_frosted_card_image(
            w, h, radius=self._radius, outer_bg=self._outer_bg, fill_hex=cur_fill, hovered=self._hovered, hero=self._hero
        )
        self._photo = ImageTk.PhotoImage(img)
        if self._bg_item is None:
            self._bg_item = self._bg_canvas.create_image(0, 0, anchor="nw", image=self._photo)
        else:
            self._bg_canvas.itemconfigure(self._bg_item, image=self._photo)

    def set_hovered(self, hovered: bool) -> None:
        if hovered == self._hovered:
            return
        self._hovered = hovered
        cur_bg = self._hover_hex if hovered else self._fill_hex
        self.body.configure(bg=cur_bg)
        self._last_sig = None
        self._redraw()


class GlassPillButton(tk.Canvas):
    """Supersampled frosted-glass capsule pill button (pearl / glass / outline / champagne / danger)."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        variant: str = "ghost",
        bg_parent: str = BG_CARD_BODY,
        height: int = 28,
        min_width: int = 0,
        padx: int = 12,
        font: tuple[Any, ...] = ("Microsoft YaHei UI", 8),
        full_width: bool = False,
    ) -> None:
        self._text = text
        self._command = command
        self._variant = variant
        self._bg_parent = bg_parent
        self._height = height
        self._min_width = min_width
        self._padx = padx
        self._font = font
        self._full_width = full_width
        self._hovered = False
        self._photo: ImageTk.PhotoImage | None = None
        self._bg_item: int | None = None
        self._txt_item: int | None = None
        self._last_sig: tuple[Any, ...] | None = None

        est_w = max(min_width, self._estimate_width(text))
        super().__init__(
            parent, width=est_w, height=height, bg=bg_parent, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.bind("<Configure>", lambda e: self._redraw(e.width, e.height))
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._command())
        self._redraw(est_w, height)

    def _estimate_width(self, text: str) -> int:
        size = int(self._font[1]) if len(self._font) >= 2 else 8
        units = sum(1.75 if ord(ch) > 127 else 0.92 for ch in text)
        return int(round(units * size + self._padx * 2 + 4))

    def _set_hover(self, flag: bool) -> None:
        if self._hovered != flag:
            self._hovered = flag
            self._last_sig = None
            self._redraw()

    def configure_pill(
        self,
        text: str | None = None,
        variant: str | None = None,
        bg_parent: str | None = None,
    ) -> None:
        if text is not None:
            self._text = text
            if not self._full_width:
                new_w = max(self._min_width, self._estimate_width(text))
                self.configure(width=new_w)
        if variant is not None:
            self._variant = variant
        if bg_parent is not None:
            self._bg_parent = bg_parent
            self.configure(bg=bg_parent)
        self._last_sig = None
        self._redraw()

    def _redraw(self, w: int | None = None, h: int | None = None) -> None:
        w = w if (w is not None and w > 4) else max(int(self["width"]), self.winfo_width())
        h = h if (h is not None and h > 4) else self._height
        sig = (w, h, self._text, self._variant, self._bg_parent, self._hovered)
        if sig == self._last_sig:
            return
        self._last_sig = sig

        ss = 2
        W, H = w * ss, h * ss
        R = H // 2 - 1
        pr, pg, pb = hex_to_rgb(self._bg_parent)

        if self._variant == "primary":
            # Luminous smoked pearlescent glass pill (matching visionOS bottom CTA)
            top_rgb = (122, 130, 145) if self._hovered else (100, 108, 122)
            bot_rgb = (78, 86, 100) if self._hovered else (66, 73, 86)
            rim_rgb = (210, 218, 232) if self._hovered else (164, 174, 192)
            txt_col = "#F8FAFC"
        elif self._variant == "outline":
            top_rgb = (44, 52, 66) if self._hovered else (34, 40, 52)
            bot_rgb = (30, 36, 48) if self._hovered else (24, 29, 39)
            rim_rgb = (182, 192, 208) if self._hovered else (126, 136, 154)
            txt_col = "#F1F5FA"
        elif self._variant == "soft":
            top_rgb = (66, 74, 88) if self._hovered else (52, 60, 74)
            bot_rgb = (48, 55, 68) if self._hovered else (40, 46, 58)
            rim_rgb = (152, 162, 180) if self._hovered else (112, 122, 140)
            txt_col = "#F3F6FB"
        elif self._variant == "champagne":
            top_rgb = (84, 68, 44) if self._hovered else (66, 54, 36)
            bot_rgb = (54, 44, 28) if self._hovered else (44, 36, 24)
            rim_rgb = (232, 196, 132)
            txt_col = "#F6DFB2"
        elif self._variant == "danger":
            top_rgb = (72, 34, 42) if self._hovered else (56, 28, 34)
            bot_rgb = (50, 24, 30) if self._hovered else (40, 20, 25)
            rim_rgb = (158, 76, 90) if self._hovered else (114, 56, 66)
            txt_col = "#FCA5A5"
        else:  # ghost frosted glass pill
            top_rgb = (52, 60, 74) if self._hovered else (38, 45, 58)
            bot_rgb = (38, 45, 58) if self._hovered else (29, 35, 46)
            rim_rgb = (118, 128, 146) if self._hovered else (76, 86, 104)
            txt_col = "#F3F6FB" if self._hovered else "#CBD5E1"

        yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
        grad_r = top_rgb[0] * (1.0 - yy) + bot_rgb[0] * yy
        grad_g = top_rgb[1] * (1.0 - yy) + bot_rgb[1] * yy
        grad_b = top_rgb[2] * (1.0 - yy) + bot_rgb[2] * yy

        m_out_img = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m_out_img).rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=255)
        m_in_img = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m_in_img).rounded_rectangle([2, 2, W - 3, H - 3], radius=max(2, R - 2), fill=255)
        m_out = np.asarray(m_out_img, dtype=np.float32) / 255.0
        m_in = np.asarray(m_in_img, dtype=np.float32) / 255.0
        m_rim = np.clip(m_out - m_in, 0.0, 1.0)

        out_r = m_in * grad_r + m_rim * rim_rgb[0] + (1.0 - m_out) * pr
        out_g = m_in * grad_g + m_rim * rim_rgb[1] + (1.0 - m_out) * pg
        out_b = m_in * grad_b + m_rim * rim_rgb[2] + (1.0 - m_out) * pb
        rgb = np.stack([np.clip(out_r, 0, 255), np.clip(out_g, 0, 255), np.clip(out_b, 0, 255)], axis=-1).astype(np.uint8)
        img = Image.fromarray(rgb, mode="RGB").resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)

        if self._bg_item is None:
            self._bg_item = self.create_image(0, 0, anchor="nw", image=self._photo)
            self._txt_item = self.create_text(w // 2, h // 2, text=self._text, fill=txt_col, font=self._font)
        else:
            self.itemconfigure(self._bg_item, image=self._photo)
            assert self._txt_item is not None
            self.coords(self._txt_item, w // 2, h // 2)
            self.itemconfigure(self._txt_item, text=self._text, fill=txt_col, font=self._font)


class GlassToggleSwitch(tk.Canvas):
    """Sleek 40x22 Apple visionOS frosted pearlescent pill toggle switch."""

    W = 40
    H = 22

    def __init__(
        self,
        parent: tk.Widget,
        command: Callable[[], None],
        checked: bool = True,
        bg_parent: str = BG_CARD_BODY,
    ) -> None:
        super().__init__(parent, width=self.W, height=self.H, bg=bg_parent, highlightthickness=0, bd=0, cursor="hand2")
        self._command = command
        self._checked = checked
        self._bg_parent = bg_parent
        self._photo: ImageTk.PhotoImage | None = None
        self._img_item: int | None = None
        self._last_sig: tuple[Any, ...] | None = None
        self.bind("<Button-1>", lambda _e: self._command())
        self._redraw()

    def set_state(self, checked: bool, bg_parent: str | None = None) -> None:
        self._checked = checked
        if bg_parent is not None:
            self._bg_parent = bg_parent
            self.configure(bg=bg_parent)
        self._redraw()

    def _redraw(self) -> None:
        sig = (self._checked, self._bg_parent)
        if sig == self._last_sig:
            return
        self._last_sig = sig

        ss = 2
        W, H = self.W * ss, self.H * ss
        pr, pg, pb = hex_to_rgb(self._bg_parent)

        img = Image.new("RGB", (W, H), (pr, pg, pb))
        draw = ImageDraw.Draw(img)
        if self._checked:
            # Frosted pearlescent luminous track + bright pure-white orb thumb
            draw.rounded_rectangle([0, 0, W - 1, H - 1], radius=H // 2, fill=(192, 200, 214))
            draw.rounded_rectangle([2, 2, W - 3, H - 3], radius=H // 2 - 2, fill=(128, 138, 154))
            tx1, ty1, tx2, ty2 = W - H + 4, 4, W - 5, H - 5
            draw.ellipse([tx1, ty1, tx2, ty2], fill=(250, 252, 255))
        else:
            draw.rounded_rectangle([0, 0, W - 1, H - 1], radius=H // 2, fill=(76, 86, 104))
            draw.rounded_rectangle([2, 2, W - 3, H - 3], radius=H // 2 - 2, fill=(32, 38, 50))
            tx1, ty1, tx2, ty2 = 5, 5, H - 6, H - 6
            draw.ellipse([tx1, ty1, tx2, ty2], fill=(156, 166, 184))

        img = img.resize((self.W, self.H), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        if self._img_item is None:
            self._img_item = self.create_image(0, 0, anchor="nw", image=self._photo)
        else:
            self.itemconfigure(self._img_item, image=self._photo)


class GlassHorizontalMeter(tk.Canvas):
    """Apple visionOS horizontal luminous pearlescent capsule progress meter."""

    def __init__(self, parent: tk.Widget, height: int = 8, bg_parent: str = BG_CARD_BODY) -> None:
        super().__init__(parent, height=height, bg=bg_parent, highlightthickness=0, bd=0)
        self._h = height
        self._bg_parent = bg_parent
        self._ratio = 0.25
        self._alert = False
        self._photo: ImageTk.PhotoImage | None = None
        self._img_item: int | None = None
        self._last_sig: tuple[Any, ...] | None = None
        self.bind("<Configure>", lambda e: self._redraw(e.width))

    def set_value(self, ratio: float, alert: bool = False) -> None:
        self._ratio = max(0.06, min(1.0, float(ratio)))
        self._alert = alert
        self._redraw()

    def _redraw(self, w: int | None = None) -> None:
        w = w if (w is not None and w > 12) else self.winfo_width()
        if w < 16:
            return
        sig = (w, self._h, round(self._ratio, 2), self._alert, self._bg_parent)
        if sig == self._last_sig:
            return
        self._last_sig = sig

        ss = 2
        W, H = w * ss, self._h * ss
        R = H // 2
        pr, pg, pb = hex_to_rgb(self._bg_parent)

        img = Image.new("RGB", (W, H), (pr, pg, pb))
        draw = ImageDraw.Draw(img)
        # Recessed frosted track
        draw.rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=(58, 66, 82))
        draw.rounded_rectangle([1, 1, W - 2, H - 2], radius=max(1, R - 1), fill=(36, 42, 54))
        # Luminous pearlescent (or soft champagne on high fatigue) fill
        fill_w = max(H, int(round(W * self._ratio)))
        fill_col = (232, 196, 132) if self._alert else (238, 242, 248)
        draw.rounded_rectangle([0, 0, fill_w - 1, H - 1], radius=R, fill=fill_col)
        img = img.resize((w, self._h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        if self._img_item is None:
            self._img_item = self.create_image(0, 0, anchor="nw", image=self._photo)
        else:
            self.itemconfigure(self._img_item, image=self._photo)
