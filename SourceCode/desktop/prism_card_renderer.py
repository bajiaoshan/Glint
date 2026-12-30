"""Glint V7.1 — HCI-Scaled Unified Smoked Frosted-Glass Renderer (All 5 Views + 20s Rest Card).

Ergonomic Sizing Principle (ISO 9241-303 + Fitts's Law):
- At standard desktop viewing distance D = 55-60 cm, a calm peripheral glance spans ~6-9 deg
  horizontally and requires >= 16-20 arcmin character height (>= 2.5-3.2 mm physical height).
- Scales the 2:3 golden-vertical glass card proportionally to active display height (~42% of
  screen height, e.g. 1.32x -> 444x666 px on 2560x1600; 1.08x -> 363x544 px on 1920x1080),
  keeping typography crisp and every hit target >= 46-64 px for effortless Fitts acquisition.

Visual Unity:
- Every single view (Home, Halo, Trend, Calib, System, and 20s Rest Countdown) shares ONE
  exact 32-bit premultiplied RGBA UpdateLayeredWindow smoked frosted-glass surface, specular
  silver rim, thin Segoe UI + Microsoft YaHei Light typography, and zero explanatory clutter.
"""

from __future__ import annotations

from collections import OrderedDict
import colorsys
from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PRISM_PNG_PATH = ROOT / "SourceCode" / "desktop" / "assets" / "glint_256.png"

BASE_CARD_W = 336
BASE_CARD_H = 504
BASE_PAD = 18

GLASS_THEME_ORDER: tuple[str, ...] = ("violet", "silver", "glacier", "emerald")
DEFAULT_GLASS_THEME = "violet"

GLASS_THEMES: dict[str, dict[str, Any]] = {
    "violet": {
        "zh": "暮光紫",
        "en": "Violet",
        "swatch": "#a78bfa",
        "halo_hex": "#a78bfa",
        # Card 2x frosted optics (bright amethyst-mist glass, crisp pure-white legibility)
        "base": (66.0, 56.0, 88.0),
        "grad": (28.0, 22.0, 38.0),
        "side_bloom": (48.0, 34.0, 66.0),
        "top_mist": (34.0, 26.0, 48.0),
        "bot_mist": (24.0, 18.0, 36.0),
        "rim_base": (176.0, 156.0, 212.0),
        "rim_gain": (79.0, 99.0, 43.0),
        "row_fill": (28, 24, 42),
        "pill_active": (118, 102, 156),
        "cta_fill": (122, 106, 160),
        # Side blade calm optics
        "blade_base": (72.0, 60.0, 96.0),
        "blade_grad": (30.0, 24.0, 42.0),
        "blade_bloom": (64.0, 48.0, 86.0),
        "blade_rim": (182.0, 162.0, 218.0),
        "blade_rim_grad": (70.0, 74.0, 37.0),
    },
    "silver": {
        "zh": "银灰白",
        "en": "Silver",
        "swatch": "#e2e8f0",
        "halo_hex": "#e2e8f0",
        "base": (68.0, 73.0, 82.0),
        "grad": (26.0, 28.0, 30.0),
        "side_bloom": (36.0, 38.0, 42.0),
        "top_mist": (28.0, 30.0, 34.0),
        "bot_mist": (20.0, 22.0, 24.0),
        "rim_base": (156.0, 162.0, 174.0),
        "rim_gain": (99.0, 93.0, 81.0),
        "row_fill": (26, 31, 41),
        "pill_active": (104, 114, 134),
        "cta_fill": (108, 116, 132),
        "blade_base": (76.0, 82.0, 92.0),
        "blade_grad": (28.0, 30.0, 32.0),
        "blade_bloom": (54.0, 56.0, 60.0),
        "blade_rim": (164.0, 170.0, 182.0),
        "blade_rim_grad": (76.0, 74.0, 68.0),
    },
    "glacier": {
        "zh": "冰川蓝",
        "en": "Glacier",
        "swatch": "#38bdf8",
        "halo_hex": "#38bdf8",
        "base": (50.0, 74.0, 96.0),
        "grad": (20.0, 30.0, 38.0),
        "side_bloom": (28.0, 54.0, 74.0),
        "top_mist": (24.0, 38.0, 50.0),
        "bot_mist": (16.0, 28.0, 38.0),
        "rim_base": (146.0, 186.0, 214.0),
        "rim_gain": (109.0, 69.0, 41.0),
        "row_fill": (20, 32, 46),
        "pill_active": (82, 122, 154),
        "cta_fill": (86, 126, 158),
        "blade_base": (56.0, 82.0, 106.0),
        "blade_grad": (24.0, 34.0, 42.0),
        "blade_bloom": (42.0, 74.0, 96.0),
        "blade_rim": (152.0, 194.0, 224.0),
        "blade_rim_grad": (82.0, 60.0, 31.0),
    },
    "emerald": {
        "zh": "翡翠雾",
        "en": "Emerald",
        "swatch": "#34d399",
        "halo_hex": "#34d399",
        "base": (48.0, 80.0, 74.0),
        "grad": (20.0, 32.0, 28.0),
        "side_bloom": (28.0, 60.0, 52.0),
        "top_mist": (22.0, 42.0, 36.0),
        "bot_mist": (16.0, 30.0, 26.0),
        "rim_base": (144.0, 198.0, 182.0),
        "rim_gain": (111.0, 57.0, 73.0),
        "row_fill": (20, 38, 34),
        "pill_active": (78, 132, 118),
        "cta_fill": (82, 136, 122),
        "blade_base": (54.0, 88.0, 82.0),
        "blade_grad": (22.0, 36.0, 32.0),
        "blade_bloom": (42.0, 78.0, 68.0),
        "blade_rim": (150.0, 206.0, 190.0),
        "blade_rim_grad": (84.0, 49.0, 65.0),
    },
}


def get_glass_theme(theme_key: str) -> dict[str, Any]:
    return GLASS_THEMES.get(theme_key, GLASS_THEMES[DEFAULT_GLASS_THEME])


def compute_ergonomic_scale(screen_h: int) -> float:
    """Compute HCI-optimal proportional scale from display vertical resolution (ISO 9241-303)."""
    # Target visual card height ~42% of display height (444x666 on 1600p, 364x546 on 1080p)
    target_h = float(screen_h) * 0.418
    return round(max(1.06, min(1.55, target_h / float(BASE_CARD_H))), 3)


def get_card_metrics(scale: float) -> tuple[int, int, int, int, int]:
    """Return (card_w, card_h, pad, win_w, win_h) in integer physical pixels."""
    cw = int(round(BASE_CARD_W * scale))
    ch = int(round(BASE_CARD_H * scale))
    pad = int(round(BASE_PAD * scale))
    return cw, ch, pad, cw + 2 * pad, ch + 2 * pad


@dataclass
class UnifiedCardState:
    view: str = "home"  # "home" | "light" | "trends" | "calib" | "system"
    lang: str = "zh"
    scale: float = 1.32
    hover_id: str = ""
    card_hovered: bool = False
    toast_text: str = ""

    # Home metrics
    score_text: str = "26"
    is_high: bool = False
    is_running: bool = True
    screen_min: float = 18.0
    blink_rate: float | None = 15.0
    nudge_on: bool = True
    halo_on: bool = True
    guard_on: bool = True
    dnd_on: bool = False

    # Halo / Light & Picker tabs
    glass_theme: str = DEFAULT_GLASS_THEME
    light_color_hex: str = "#a78bfa"
    picker_h: float = 0.715  # [0..1]
    picker_s: float = 0.444  # [0..1]
    picker_v: float = 0.980  # [0..1]
    light_presets: list[str] = field(
        default_factory=lambda: ["#34d399", "#2dd4bf", "#38bdf8", "#818cf8", "#a78bfa", "#e2e8f0"]
    )
    saved_colors: list[str] = field(default_factory=list)
    auto_brightness: bool = True
    edge_intensity: float = 0.30
    smart_silence: bool = True
    flow_gate: bool = True
    preview_high: bool = False

    # Trends tab
    sample_count: int = 0
    avg_blink: float = 0.0
    breaks_done: int = 0
    trend_buckets: list[dict[str, Any]] = field(default_factory=list)
    bias_offset: float = 0.0

    # Calib tab
    calibrating: bool = False
    calib_progress: float = 0.0
    calib_blink_ms: float = 180.0
    calib_dist_cm: float = 52.0
    glasses_comp: bool = False
    high_threshold: float = 82.0

    # System tab
    scene_mode: str = "办公"
    source_mode: str = "camera"
    sim_preset: str = "normal"
    rest_chime: bool = True
    always_on_top: bool = False


_FONT_CACHE: dict[tuple[tuple[str, ...], int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_PRISM_CACHE: dict[int, Image.Image] = {}
_BASE_SHELL_CACHE: dict[tuple[int, int, int, str, str], Image.Image] = {}
_CONTENT_1X_CACHE: dict[tuple[Any, ...], tuple[Image.Image, np.ndarray, dict[str, tuple[int, int, int, int]], tuple[int, int, int, int] | None]] = {}


def _state_data_key(st: UnifiedCardState) -> tuple[Any, ...]:
    """Key representing everything EXCEPT hover_id and card_hovered."""
    return (
        st.view,
        st.lang,
        st.scale,
        st.glass_theme,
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


def _apply_1x_hover_fast(
    base_rgba: Image.Image,
    base_bgra: np.ndarray,
    hits: dict[str, tuple[int, int, int, int]],
    state: UnifiedCardState,
) -> np.ndarray:
    """Zero-stutter 1x dirty-rect hover compositor (< 2 ms vs 234 ms full 2x re-render)."""
    if not state.card_hovered and not state.hover_id:
        return base_bgra

    out = base_bgra.copy()
    s = state.scale
    bw, bh = base_rgba.size

    def blend_region(x1: int, y1: int, x2: int, y2: int, patch_rgba: Image.Image) -> None:
        rx1, ry1 = max(0, x1), max(0, y1)
        rx2, ry2 = min(bw, x2), min(bh, y2)
        if rx2 <= rx1 or ry2 <= ry1:
            return
        sub = patch_rgba.crop((rx1 - x1, ry1 - y1, rx2 - x1, ry2 - y1))
        reg = base_rgba.crop((rx1, ry1, rx2, ry2))
        blended = Image.alpha_composite(reg, sub)
        arr = np.asarray(blended, dtype=np.uint16)
        a = arr[..., 3]
        dst = out[ry1:ry2, rx1:rx2]
        dst[..., 0] = ((arr[..., 2] * a + 127) // 255).astype(np.uint8)
        dst[..., 1] = ((arr[..., 1] * a + 127) // 255).astype(np.uint8)
        dst[..., 2] = ((arr[..., 0] * a + 127) // 255).astype(np.uint8)
        dst[..., 3] = a.astype(np.uint8)

    # 1) On Home view, gently reveal top-bar minimize & close icons when cursor enters card
    if state.view == "home" and (state.card_hovered or state.hover_id in ("min_btn", "close_btn")):
        rx1 = int(round((BASE_PAD + 194) * s))
        ry1 = int(round((BASE_PAD + 18) * s))
        rx2 = int(round((BASE_PAD + 248) * s))
        ry2 = int(round((BASE_PAD + 46) * s))
        p = Image.new("RGBA", (max(4, rx2 - rx1), max(4, ry2 - ry1)), (0, 0, 0, 0))
        d = ImageDraw.Draw(p, "RGBA")
        lw = max(1, int(round(1.5 * s)))
        mc = (255, 255, 255, 240) if state.hover_id == "min_btn" else (210, 218, 230, 155)
        cc = (252, 165, 165, 245) if state.hover_id == "close_btn" else (210, 218, 230, 155)
        my = int(round(14 * s))
        d.line([int(round(9 * s)), my, int(round(21 * s)), my], fill=mc, width=lw)
        xc = int(round(40 * s))
        xr = max(3, int(round(4.2 * s)))
        d.line([xc - xr, my - xr, xc + xr, my + xr], fill=cc, width=lw)
        d.line([xc - xr, my + xr, xc + xr, my - xr], fill=cc, width=lw)
        blend_region(rx1, ry1, rx2, ry2, p)

    # 2) Subtle luminous Apple frosted-glass hover sheen over the active control only
    hid = state.hover_id
    if hid and hid in hits and hid not in ("bright_slider", "sv_pad", "hue_bar", "min_btn", "close_btn"):
        x1, y1, x2, y2 = hits[hid]
        w, h = max(4, x2 - x1), max(4, y2 - y1)
        p = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(p, "RGBA")
        if hid in ("status_dot", "open_settings") or hid.startswith("preset_") or hid.startswith("saved_") or hid.startswith("theme_"):
            r = min(w, h) // 2 - 1
            d.ellipse([w // 2 - r, h // 2 - r, w // 2 + r, h // 2 + r], fill=(255, 255, 255, 26), outline=(255, 255, 255, 95), width=1)
        else:
            is_row = hid.startswith("toggle_") and hid not in ("toggle_auto_bright", "toggle_preview")
            rad = int(round(14 * s)) if is_row else (h // 2)
            d.rounded_rectangle([0, 0, w - 1, h - 1], radius=rad, fill=(255, 255, 255, 22), outline=(255, 255, 255, 115), width=1)
        blend_region(x1, y1, x2, y2, p)

    return out


def _composite_patch(base: Image.Image, patch: Image.Image, x: int, y: int) -> None:
    """In-place alpha-composite a small RGBA patch onto base at (x, y) — 50x faster than full-canvas composite."""
    bw, bh = base.size
    pw, ph = patch.size
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(bw, x + pw)
    y2 = min(bh, y + ph)
    if x2 <= x1 or y2 <= y1:
        return
    crop_patch = patch.crop((x1 - x, y1 - y, x2 - x, y2 - y))
    region = base.crop((x1, y1, x2, y2))
    base.paste(Image.alpha_composite(region, crop_patch), (x1, y1))


def _font(candidates: tuple[str, ...], px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    px = max(10, int(px))
    key = (candidates, px)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for name in candidates:
        for prefix in ("C:/Windows/Fonts/", ""):
            try:
                f = ImageFont.truetype(prefix + name, px)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                continue
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _get_prism(px: int) -> Image.Image | None:
    if px in _PRISM_CACHE:
        return _PRISM_CACHE[px]
    if not PRISM_PNG_PATH.exists():
        return None
    im = Image.open(PRISM_PNG_PATH).convert("RGBA").resize((px, px), Image.Resampling.LANCZOS)
    _PRISM_CACHE[px] = im
    return im


def _hex_rgb(h: str) -> tuple[int, int, int]:
    s = h.lstrip("#")
    if len(s) != 6:
        return (52, 211, 153)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def render_frosted_shell_2x(
    card_w: int,
    card_h: int,
    pad: int,
    radius: int = 26,
    mood: str = "calm",
    glass_theme: str = DEFAULT_GLASS_THEME,
) -> Image.Image:
    """Pre-compute a 2x supersampled frosted-glass shell with 4 calm themes & fatigue warm-amber mood.

    - mood == 'calm': Bright luminous frosted glass tinted by glass_theme (violet / silver / glacier / emerald).
    - mood == 'fatigue': Deep smoked obsidian glass with warm amber-gold glow (unambiguous high-fatigue cue).
    """
    tkey = glass_theme if glass_theme in GLASS_THEMES else DEFAULT_GLASS_THEME
    key = (card_w, card_h, pad, mood, "fatigue" if mood == "fatigue" else tkey)
    if key in _BASE_SHELL_CACHE:
        return _BASE_SHELL_CACHE[key]

    ss = 2
    win_w, win_h = card_w + 2 * pad, card_h + 2 * pad
    W, H = win_w * ss, win_h * ss
    p = pad * ss
    cw, ch = card_w * ss, card_h * ss
    x1, y1, x2, y2 = p, p, p + cw - 1, p + ch - 1
    rad = int(round(radius * (card_w / float(BASE_CARD_W)))) * ss

    m_out_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m_out_img).rounded_rectangle([x1, y1, x2, y2], radius=rad, fill=255)
    m_in_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m_in_img).rounded_rectangle([x1 + 2, y1 + 2, x2 - 2, y2 - 2], radius=max(4, rad - 2), fill=255)

    shadow_img = m_out_img.filter(ImageFilter.GaussianBlur(radius=int(10 * (card_w / float(BASE_CARD_W))) * ss))
    m_out = np.asarray(m_out_img, dtype=np.float32) / 255.0
    m_in = np.asarray(m_in_img, dtype=np.float32) / 255.0
    m_rim = np.clip(m_out - m_in, 0.0, 1.0)
    shadow = np.asarray(shadow_img, dtype=np.float32) / 255.0

    lx = np.clip((np.arange(W, dtype=np.float32)[None, :] - x1) / float(cw), 0.0, 1.0)
    ly = np.clip((np.arange(H, dtype=np.float32)[:, None] - y1) / float(ch), 0.0, 1.0)

    side_bloom = np.exp(-(((lx - 0.86) / 0.44) ** 2 + ((ly - 0.44) / 0.36) ** 2))
    top_mist = np.exp(-(((lx - 0.32) / 0.54) ** 2 + ((ly - 0.04) / 0.26) ** 2))
    bot_mist = np.exp(-(((lx - 0.68) / 0.48) ** 2 + ((ly - 0.96) / 0.24) ** 2))

    if mood == "fatigue":
        # Fatigued state: deep smoked obsidian glass with warm golden-amber ambient glow
        cool_r = 28.0 + (1.0 - ly) * 14.0
        cool_g = 30.0 + (1.0 - ly) * 14.0
        cool_b = 36.0 + (1.0 - ly) * 16.0
        body_r = np.clip(cool_r + side_bloom * 64.0 + top_mist * 18.0 + bot_mist * 16.0, 0, 255)
        body_g = np.clip(cool_g + side_bloom * 48.0 + top_mist * 16.0 + bot_mist * 12.0, 0, 255)
        body_b = np.clip(cool_b + side_bloom * 22.0 + top_mist * 14.0 + bot_mist * 10.0, 0, 255)
    else:
        th = GLASS_THEMES[tkey]
        br, bg, bb = th["base"]
        gr, gg, gb = th["grad"]
        sr, sg, sb = th["side_bloom"]
        tr, tg, tb = th["top_mist"]
        mr, mg, mb = th["bot_mist"]
        cool_r = br + (1.0 - ly) * gr
        cool_g = bg + (1.0 - ly) * gg
        cool_b = bb + (1.0 - ly) * gb
        body_r = np.clip(cool_r + side_bloom * sr + top_mist * tr + bot_mist * mr, 0, 255)
        body_g = np.clip(cool_g + side_bloom * sg + top_mist * tg + bot_mist * mg, 0, 255)
        body_b = np.clip(cool_b + side_bloom * sb + top_mist * tb + bot_mist * mb, 0, 255)

    rng = np.random.default_rng(7171)
    grain = rng.normal(0.0, 1.8, (H, W)).astype(np.float32)
    body_r = np.clip(body_r + grain, 0, 255)
    body_g = np.clip(body_g + grain, 0, 255)
    body_b = np.clip(body_b + grain, 0, 255)

    rim_spec = (
        0.48
        + np.exp(-(((lx - 0.14) / 0.28) ** 2 + (ly / 0.16) ** 2)) * 0.52
        + np.exp(-(((lx - 0.88) / 0.28) ** 2 + ((1.0 - ly) / 0.18) ** 2)) * 0.48
        + np.exp(-(((lx - 0.92) / 0.16) ** 2 + ((ly - 0.45) / 0.32) ** 2)) * 0.30
    )
    if mood == "fatigue":
        rim_r = np.clip(142.0 + rim_spec * 112.0, 0, 255)
        rim_g = np.clip(126.0 + rim_spec * 102.0, 0, 255)
        rim_b = np.clip(102.0 + rim_spec * 88.0, 0, 255)
    else:
        th = GLASS_THEMES[tkey]
        rb_r, rb_g, rb_b = th["rim_base"]
        rg_r, rg_g, rg_b = th["rim_gain"]
        rim_r = np.clip(rb_r + rim_spec * rg_r, 0, 255)
        rim_g = np.clip(rb_g + rim_spec * rg_g, 0, 255)
        rim_b = np.clip(rb_b + rim_spec * rg_b, 0, 255)

    out_a = np.clip(m_out * 250.0 + m_rim * 5.0 + (1.0 - m_out) * shadow * 102.0, 0, 255)
    out_r = np.where(m_out > 0.01, m_in * body_r + m_rim * rim_r, 6.0)
    out_g = np.where(m_out > 0.01, m_in * body_g + m_rim * rim_g, 8.0)
    out_b = np.where(m_out > 0.01, m_in * body_b + m_rim * rim_b, 12.0)

    rgba = np.stack([out_r, out_g, out_b, out_a], axis=-1).astype(np.uint8)
    shell = Image.fromarray(rgba, mode="RGBA")
    _BASE_SHELL_CACHE[key] = shell
    return shell


def rgba_to_bgra_bytes(rgba_img: Image.Image) -> bytes:
    """Fast vectorized RGBA -> premultiplied BGRA raw bytes for Win32 UpdateLayeredWindow."""
    arr = np.asarray(rgba_img, dtype=np.uint16)
    a = arr[..., 3]
    bgra = np.empty(arr.shape, dtype=np.uint8)
    bgra[..., 0] = ((arr[..., 2] * a + 127) // 255).astype(np.uint8)
    bgra[..., 1] = ((arr[..., 1] * a + 127) // 255).astype(np.uint8)
    bgra[..., 2] = ((arr[..., 0] * a + 127) // 255).astype(np.uint8)
    bgra[..., 3] = a.astype(np.uint8)
    return bgra.tobytes()


def rgba_2x_to_bgra(img_2x: Image.Image, win_w: int, win_h: int) -> np.ndarray:
    resized = img_2x.resize((win_w, win_h), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.uint16)
    a = arr[..., 3]
    bgra = np.empty(arr.shape, dtype=np.uint8)
    bgra[..., 0] = ((arr[..., 2] * a + 127) // 255).astype(np.uint8)
    bgra[..., 1] = ((arr[..., 1] * a + 127) // 255).astype(np.uint8)
    bgra[..., 2] = ((arr[..., 0] * a + 127) // 255).astype(np.uint8)
    bgra[..., 3] = a.astype(np.uint8)
    return bgra


def _draw_gear(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, col: tuple[int, int, int, int], w: int) -> None:
    pts = []
    for i in range(16):
        ang = math.radians(i * 22.5)
        rad = r if i % 2 == 0 else r * 0.72
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, outline=col, width=w)
    ir = r * 0.34
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], outline=col, width=w)


def _draw_eye(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, col: tuple[int, int, int, int], w: int) -> None:
    draw.arc([cx - r, cy - r * 0.65, cx + r, cy + r * 0.65], start=195, end=345, fill=col, width=w)
    draw.arc([cx - r, cy - r * 0.65, cx + r, cy + r * 0.65], start=15, end=165, fill=col, width=w)
    ir = r * 0.34
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], fill=col)


def _draw_sun(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, col: tuple[int, int, int, int], w: int) -> None:
    ir = r * 0.42
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], outline=col, width=w)
    for deg in range(0, 360, 45):
        a = math.radians(deg)
        draw.line([cx + r * 0.68 * math.cos(a), cy + r * 0.68 * math.sin(a), cx + r * math.cos(a), cy + r * math.sin(a)], fill=col, width=w)


def _draw_bar(img: Image.Image, x1: int, y1: int, x2: int, y2: int, ratio: float, alert: bool = False) -> Image.Image:
    h = max(8, y2 - y1)
    r = h // 2
    pad = 14
    pw = (x2 - x1) + pad * 2
    ph = h + pad * 2
    ratio = max(0.08, min(1.0, float(ratio)))
    fw = max(h + 4, int(round((x2 - x1) * ratio)))

    glow = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.rounded_rectangle([pad, pad - 2, pad + fw, pad + h + 2], radius=r + 2, fill=(245, 206, 138, 115) if alert else (255, 255, 255, 118))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=6))
    d = ImageDraw.Draw(glow, "RGBA")
    d.rounded_rectangle([pad, pad, pad + (x2 - x1), pad + h], radius=r, fill=(255, 255, 255, 32), outline=(255, 255, 255, 74), width=2)
    d.rounded_rectangle([pad, pad, pad + fw, pad + h], radius=r, fill=(245, 212, 152, 245) if alert else (255, 255, 255, 255))
    _composite_patch(img, glow, x1 - pad, y1 - pad)
    return img


def _draw_switch(img: Image.Image, sx2: int, cy: int, checked: bool, unit: float) -> Image.Image:
    """Alpha-composite switch pill onto frosted glass (never punches low-alpha holes in card)."""
    sw_w = int(round(34 * unit))
    sw_h = int(round(20 * unit))
    sx1 = sx2 - sw_w
    sy1 = cy - sw_h // 2
    pad = 4
    ov = Image.new("RGBA", (sw_w + pad * 2, sw_h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    ocx2 = pad + sw_w
    ocy = pad + sw_h // 2
    if checked:
        d.rounded_rectangle([pad, pad, ocx2, pad + sw_h], radius=sw_h // 2, fill=(238, 242, 248, 178), outline=(255, 255, 255, 228), width=2)
        tr = sw_h // 2 - max(3, int(round(2.5 * unit)))
        tcx = ocx2 - sw_h // 2
        d.ellipse([tcx - tr, ocy - tr, tcx + tr, ocy + tr], fill=(255, 255, 255, 255))
    else:
        d.rounded_rectangle([pad, pad, ocx2, pad + sw_h], radius=sw_h // 2, fill=(20, 24, 34, 195), outline=(220, 226, 238, 108), width=2)
        tr = sw_h // 2 - max(3, int(round(3.0 * unit)))
        tcx = pad + sw_h // 2
        d.ellipse([tcx - tr, ocy - tr, tcx + tr, ocy + tr], fill=(228, 232, 240, 235))
    _composite_patch(img, ov, sx1 - pad, sy1 - pad)
    return img


def _draw_glass_pill(
    img: Image.Image,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    active: bool = False,
    hovered: bool = False,
    variant: str = "pill",
    radius: int | None = None,
    theme_tint: dict[str, Any] | None = None,
) -> Image.Image:
    w = max(4, x2 - x1)
    h = max(4, y2 - y1)
    r = (h // 2) if radius is None else radius
    pad = 16 if variant == "cta" else 2
    pw, ph = w + pad * 2, h + pad * 2
    cta_rgb = theme_tint["cta_fill"] if theme_tint else (108, 116, 132)
    act_rgb = theme_tint["pill_active"] if theme_tint else (104, 114, 134)
    row_rgb = theme_tint["row_fill"] if theme_tint else (18, 22, 31)

    if variant == "cta":
        ov = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        gd = ImageDraw.Draw(ov, "RGBA")
        gd.ellipse([pad + int(w * 0.08), pad - 6, pad + int(w * 0.36), pad + 10], fill=(255, 255, 255, 130 if hovered else 92))
        gd.ellipse([pad + int(w * 0.64), pad + h - 10, pad + int(w * 0.92), pad + h + 6], fill=(240, 245, 255, 110 if hovered else 76))
        ov = ov.filter(ImageFilter.GaussianBlur(radius=6))
        fill = (cta_rgb[0], cta_rgb[1], cta_rgb[2], 175 if hovered else 145)
        rim = (255, 255, 255, 235 if hovered else 195)
        tcol = (255, 255, 255, 255)
    else:
        ov = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        if variant == "champagne":
            fill = (164, 128, 70, 165 if hovered else 135)
            rim = (246, 216, 158, 235)
            tcol = (255, 246, 224, 255)
        elif variant == "danger":
            fill = (132, 46, 58, 160 if hovered else 128)
            rim = (240, 138, 150, 210 if hovered else 165)
            tcol = (255, 232, 236, 255)
        elif active:
            fill = (act_rgb[0], act_rgb[1], act_rgb[2], 175 if hovered else 148)
            rim = (248, 250, 255, 228)
            tcol = (255, 255, 255, 255)
        else:
            fill = (max(10, row_rgb[0] - 6), max(12, row_rgb[1] - 6), max(16, row_rgb[2] - 6), 148 if hovered else 118)
            rim = (232, 238, 248, 175 if hovered else 120)
            tcol = (255, 255, 255, 255 if hovered else 248)

    d = ImageDraw.Draw(ov, "RGBA")
    d.rounded_rectangle([pad, pad, pad + w, pad + h], radius=r, fill=fill, outline=rim, width=2)
    d.text((pad + w // 2, pad + h // 2), text, fill=tcol, font=font, anchor="mm")
    _composite_patch(img, ov, x1 - pad, y1 - pad)
    return img


def _draw_row_box(
    img: Image.Image,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    unit: float,
    hovered: bool = False,
    theme_tint: dict[str, Any] | None = None,
) -> Image.Image:
    w = max(4, x2 - x1)
    h = max(4, y2 - y1)
    ov = Image.new("RGBA", (w + 2, h + 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rad = int(round(14 * unit))
    rr, rg, rb = theme_tint["row_fill"] if theme_tint else (26, 31, 41)
    d.rounded_rectangle(
        [0, 0, w, h],
        radius=rad,
        fill=(rr, rg, rb, 148 if hovered else 128),
        outline=(236, 242, 252, 185 if hovered else 138),
        width=2,
    )
    _composite_patch(img, ov, x1, y1)
    return img


_HUE_BAR_CACHE: dict[tuple[int, int], Image.Image] = {}


def _build_sv_square_rgba(w: int, h: int, hue: float, radius: int) -> Image.Image:
    """Fast vectorized 2D Saturation x Value rounded gradient square for the active hue."""
    hr, hg, hb = colorsys.hsv_to_rgb(max(0.0, min(1.0, hue)), 1.0, 1.0)
    s_col = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    v_row = np.linspace(1.0, 0.0, h, dtype=np.float32)[:, None]

    r = ((1.0 - s_col) + s_col * hr) * v_row * 255.0
    g = ((1.0 - s_col) + s_col * hg) * v_row * 255.0
    b = ((1.0 - s_col) + s_col * hb) * v_row * 255.0

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    rgba = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255), np.asarray(mask, dtype=np.float32)], axis=-1).astype(np.uint8)
    im = Image.fromarray(rgba, mode="RGBA")
    ImageDraw.Draw(im, "RGBA").rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=(245, 248, 255, 160), width=2)
    return im


def _get_hue_bar_rgba(w: int, h: int) -> Image.Image:
    key = (w, h)
    if key in _HUE_BAR_CACHE:
        return _HUE_BAR_CACHE[key]
    hs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    h6 = hs * 6.0
    i = np.floor(h6).astype(np.int32) % 6
    f = h6 - np.floor(h6)
    r = np.choose(i, [1.0, 1.0 - f, 0.0, 0.0, f, 1.0]) * 255.0
    g = np.choose(i, [f, 1.0, 1.0, 1.0 - f, 0.0, 0.0]) * 255.0
    b = np.choose(i, [0.0, 0.0, f, 1.0, 1.0, 1.0 - f]) * 255.0

    rgb = np.broadcast_to(np.stack([r, g, b], axis=-1)[None, :, :], (h, w, 3))
    mask = Image.new("L", (w, h), 0)
    rad = h // 2
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=rad, fill=255)
    rgba = np.concatenate([rgb.astype(np.uint8), np.asarray(mask, dtype=np.uint8)[..., None]], axis=-1)
    im = Image.fromarray(rgba, mode="RGBA")
    ImageDraw.Draw(im, "RGBA").rounded_rectangle([0, 0, w - 1, h - 1], radius=rad, outline=(245, 248, 255, 165), width=2)
    _HUE_BAR_CACHE[key] = im
    return im


def render_unified_card_bgra(state: UnifiedCardState) -> tuple[np.ndarray, dict[str, tuple[int, int, int, int]], tuple[int, int, int, int] | None]:
    """Render any of the 5 unified Glint views; uses 1x dirty-rect hover fast-path (< 2 ms)."""
    dkey = _state_data_key(state)
    cached = _CONTENT_1X_CACHE.get(dkey)
    if cached is not None:
        base_rgba, base_bgra, hits, slider_rect = cached
        return _apply_1x_hover_fast(base_rgba, base_bgra, hits, state), hits, slider_rect

    # Render crisp 2x supersampled base (4 calm frosted-glass themes vs warm smoked fatigue mood)
    s = state.scale
    ss = 2
    u = s * ss  # 1 base logical px -> u pixels in 2x canvas
    card_w, card_h, pad, win_w, win_h = get_card_metrics(s)
    mood = "fatigue" if (state.is_high or state.preview_high) else "calm"
    active_theme_key = state.glass_theme if state.glass_theme in GLASS_THEMES else DEFAULT_GLASS_THEME
    theme_tint = None if mood == "fatigue" else GLASS_THEMES[active_theme_key]
    img = render_frosted_shell_2x(card_w, card_h, pad, mood=mood, glass_theme=active_theme_key).copy()
    shell_alpha = img.getchannel("A")

    def draw_row(im: Image.Image, rx1: int, ry1: int, rx2: int, ry2: int, hov: bool = False) -> Image.Image:
        return _draw_row_box(im, rx1, ry1, rx2, ry2, u, hovered=hov, theme_tint=theme_tint)

    def draw_pill(
        im: Image.Image,
        px1: int,
        py1: int,
        px2: int,
        py2: int,
        txt: str,
        fnt: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        active: bool = False,
        hovered: bool = False,
        variant: str = "pill",
        radius: int | None = None,
    ) -> Image.Image:
        return _draw_glass_pill(im, px1, py1, px2, py2, txt, fnt, active=active, hovered=hovered, variant=variant, radius=radius, theme_tint=theme_tint)

    hits: dict[str, tuple[int, int, int, int]] = {}
    slider_rect: tuple[int, int, int, int] | None = None
    is_en = state.lang == "en"

    def px(bx: float) -> int:
        return int(round((BASE_PAD + bx) * u))

    def py(by: float) -> int:
        return int(round((BASE_PAD + by) * u))

    def add_hit(hid: str, bx1: float, by1: float, bx2: float, by2: float) -> tuple[int, int, int, int]:
        # Store in 1x window coordinates for mouse hit testing; return 2x drawing coords
        hits[hid] = (
            int(round((BASE_PAD + bx1) * s)),
            int(round((BASE_PAD + by1) * s)),
            int(round((BASE_PAD + bx2) * s)),
            int(round((BASE_PAD + by2) * s)),
        )
        return px(bx1), py(by1), px(bx2), py(by2)

    f_brand = _font(("seguisb.ttf", "segoeuib.ttf"), int(round(15 * u)))
    f_lbl = _font(("msyh.ttc", "segoeui.ttf"), int(round((11.5 if is_en else 12) * u)))
    f_sm = _font(("msyh.ttc", "segoeui.ttf"), int(round((10.5 if is_en else 11) * u)))
    f_val = _font(("msyh.ttc", "seguisb.ttf", "segoeui.ttf"), int(round(11.5 * u)))
    f_cta = _font(("msyh.ttc", "segoeui.ttf"), int(round(13 * u)))
    lw = max(2, int(round(1.4 * u)))

    # ================================================================ #
    # Shared Top Header (Home shows Prism+Glint + dot + gear; Settings shows <- + Settings + tabs)
    # ================================================================ #
    draw = ImageDraw.Draw(img, "RGBA")
    if state.view == "home":
        prism = _get_prism(int(round(28 * u)))
        if prism is not None:
            img.alpha_composite(prism, (px(20), py(18)))
            draw = ImageDraw.Draw(img, "RGBA")
        draw.text((px(56), py(32)), "Glint", fill=(255, 255, 255, 255), font=f_brand, anchor="lm")

        # Hover-only minimize & close hit areas (rendered dynamically in 1x fast hover pass!)
        add_hit("min_btn", 196, 14, 222, 48)
        add_hit("close_btn", 222, 14, 246, 48)

        # Glowing status dot (local patch blur)
        add_hit("status_dot", 248, 14, 276, 48)
        dcx, dcy = px(262), py(32)
        if state.is_running:
            gr = int(round(8 * u))
            gpad = int(round(10 * u))
            gp = Image.new("RGBA", (gr * 2 + gpad * 2, gr * 2 + gpad * 2), (0, 0, 0, 0))
            dgd = ImageDraw.Draw(gp, "RGBA")
            c0 = gr + gpad
            dgd.ellipse([c0 - gr, c0 - gr, c0 + gr, c0 + gr], fill=(242, 206, 146, 150) if state.is_high else (255, 255, 255, 140))
            gp = gp.filter(ImageFilter.GaussianBlur(radius=max(2, int(4 * u))))
            _composite_patch(img, gp, dcx - c0, dcy - c0)
            draw = ImageDraw.Draw(img, "RGBA")
            dcol = (245, 212, 150, 255) if state.is_high else (255, 255, 255, 255)
        else:
            dcol = (140, 148, 162, 165)
        dr = int(round((5 if state.hover_id == "status_dot" else 4) * u))
        draw.ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr], fill=dcol)

        # Top-right Gear icon
        add_hit("open_settings", 280, 14, 318, 48)
        gcol = (255, 255, 255, 248) if state.hover_id == "open_settings" else (220, 226, 236, 195)
        _draw_gear(draw, px(298), py(32), 10 * u, gcol, w=lw)
    else:
        # Unified Settings / Picker Header inside the EXACT same frosted glass card
        is_picker = state.view == "picker"
        back_id = "back_light" if is_picker else "back_home"
        bx1, by1, bx2, by2 = add_hit(back_id, 18, 16, 84, 46)
        img = draw_pill(img, bx1, by1, bx2, by2, "←  " + ("Back" if is_en else "返回"), f_sm, hovered=state.hover_id == back_id)
        draw = ImageDraw.Draw(img, "RGBA")
        f_hdr = _font(("msyh.ttc", "msyhl.ttc", "seguisb.ttf"), int(round(13.5 * u)))
        hdr_txt = ("Color Picker" if is_en else "调色盘") if is_picker else ("Settings" if is_en else "设置")
        draw.text((px(BASE_CARD_W * 0.5), py(31)), hdr_txt, fill=(255, 255, 255, 255), font=f_hdr, anchor="mm")

        # Close/Minimize on right of header
        add_hit("min_btn", 268, 16, 292, 46)
        add_hit("close_btn", 294, 16, 318, 46)
        my = py(31)
        mc = (255, 255, 255, 240) if state.hover_id == "min_btn" else (210, 218, 230, 180)
        cc = (252, 165, 165, 245) if state.hover_id == "close_btn" else (210, 218, 230, 180)
        draw.line([px(274), my, px(286), my], fill=mc, width=lw)
        xc, xr = px(306), int(round(4.2 * u))
        draw.line([xc - xr, my - xr, xc + xr, my + xr], fill=cc, width=lw)
        draw.line([xc - xr, my + xr, xc + xr, my - xr], fill=cc, width=lw)

        if not is_picker:
            # 4 Segmented Frosted Tabs (Halo / Trend / Calib / System)
            tabs = [
                ("tab_light", "light", "Halo" if is_en else "灯带"),
                ("tab_trends", "trends", "Trend" if is_en else "趋势"),
                ("tab_calib", "calib", "Calib" if is_en else "校准"),
                ("tab_system", "system", "System" if is_en else "系统"),
            ]
            tw = 67
            gap = 6.5
            tx = 24.0
            for tid, vkey, tlbl in tabs:
                x1, y1, x2, y2 = add_hit(tid, tx, 60, tx + tw, 88)
                img = draw_pill(img, x1, y1, x2, y2, tlbl, f_sm, active=(state.view == vkey), hovered=(state.hover_id == tid))
                tx += tw + gap

    # ================================================================ #
    # VIEW 0: HOME (1:1 Concept B)
    # ================================================================ #
    if state.view == "home":
        draw = ImageDraw.Draw(img, "RGBA")
        cx = px(BASE_CARD_W * 0.5)
        f_score = _font(("segoeui.ttf", "segoeuil.ttf"), int(round(62 * u)))
        scol = (246, 216, 162, 255) if state.is_high else (255, 255, 255, 255)
        draw.text((cx, py(116)), state.score_text, fill=scol, font=f_score, anchor="mm")
        f_sub = _font(("msyh.ttc", "segoeui.ttf"), int(round(13 * u)))
        draw.text((cx, py(162)), "Fatigue Index" if is_en else "疲劳指数", fill=(255, 255, 255, 245), font=f_sub, anchor="mm")

        # Bar 1: Screen Time
        m1y = py(202)
        _draw_eye(draw, px(32), m1y, 7 * u, (255, 255, 255, 255), w=lw)
        draw.text((px(46), m1y), "Screen Time" if is_en else "连续用眼", fill=(255, 255, 255, 255), font=f_sm, anchor="lm")
        draw.text((px(124 if is_en else 104), m1y), f"{int(round(state.screen_min))}m", fill=(255, 255, 255, 255), font=f_val, anchor="lm")
        img = _draw_bar(img, px(24), py(216), px(312), py(226), state.screen_min / 60.0, alert=state.is_high)

        # Bar 2: Blink Rate
        draw = ImageDraw.Draw(img, "RGBA")
        m2y = py(254)
        _draw_sun(draw, px(32), m2y, 6.5 * u, (255, 255, 255, 255), w=lw)
        draw.text((px(46), m2y), "Blink Rate" if is_en else "眨眼频率", fill=(255, 255, 255, 255), font=f_sm, anchor="lm")
        if state.blink_rate is None:
            btxt, brat = "--", 0.08
        else:
            btxt = f"{int(round(state.blink_rate))}/m" if is_en else f"{int(round(state.blink_rate))}/分"
            brat = state.blink_rate / 20.0
        draw.text((px(114 if is_en else 104), m2y), btxt, fill=(255, 255, 255, 255), font=f_val, anchor="lm")
        img = _draw_bar(img, px(24), py(268), px(312), py(278), brat, alert=state.is_high)

        # 2x2 Frosted Toggle Pills
        toggles = [
            ("toggle_nudge", 24, 300, 162, 348, "Rest Alert" if is_en else "远眺提醒", state.nudge_on),
            ("toggle_halo", 174, 300, 312, 348, "Edge Halo" if is_en else "柔光护眼", state.halo_on),
            ("toggle_guard", 24, 358, 162, 406, "Blink Guard" if is_en else "眨眼检测", state.guard_on),
            ("toggle_dnd", 174, 358, 312, 406, "Quiet 30m" if is_en else "心流静音", state.dnd_on),
        ]
        for tid, bx1, by1, bx2, by2, lbl, chk in toggles:
            x1, y1, x2, y2 = add_hit(tid, bx1, by1, bx2, by2)
            img = draw_row(img, x1, y1, x2, y2, hov=(state.hover_id == tid))
            d = ImageDraw.Draw(img, "RGBA")
            cy = (y1 + y2) // 2
            d.text((x1 + int(round(13 * u)), cy), lbl, fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
            img = _draw_switch(img, x2 - int(round(11 * u)), cy, chk, u)

        # Bottom CTA
        cx1, cy1, cx2, cy2 = add_hit("cta_rest", 24, 426, 312, 476)
        img = draw_pill(img, cx1, cy1, cx2, cy2, "Rest Now" if is_en else "立即休息", f_cta, hovered=(state.hover_id == "cta_rest"), variant="cta")

    # ================================================================ #
    # VIEW 1: SETTINGS -> HALO (Glass Theme + Halo Color + Brightness + Switches)
    # ================================================================ #
    elif state.view == "light":
        # Row 1: Frosted Glass Theme Switcher (4 luminous frosted optics; auto-syncs default halo color)
        img = draw_row(img, px(24), py(98), px(312), py(140))
        d = ImageDraw.Draw(img, "RGBA")
        active_meta = GLASS_THEMES[active_theme_key]
        th_name = active_meta["en"] if is_en else active_meta["zh"]
        th_lbl = f"Glass · {th_name}" if is_en else f"主题 · {th_name}"
        d.text((px(38), py(119)), th_lbl, fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")

        tx_dot = 196.0
        for tkey in GLASS_THEME_ORDER:
            meta = GLASS_THEMES[tkey]
            r1, r2, r3, r4 = add_hit(f"theme_{tkey}", tx_dot - 12, 107, tx_dot + 12, 131)
            tr, tg, tb = _hex_rgb(meta["swatch"])
            dcx, dcy = (r1 + r3) // 2, (r2 + r4) // 2
            dr = int(round(8.0 * u))
            if tkey == active_theme_key:
                rr = dr + int(round(3.2 * u))
                d.ellipse([dcx - rr, dcy - rr, dcx + rr, dcy + rr], outline=(255, 255, 255, 245), width=2)
            d.ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr], fill=(tr, tg, tb, 255), outline=(255, 255, 255, 135), width=1)
            tx_dot += 30.0

        # Card 2: Halo Color (HEX + Picker + Preset Dots + Saved Dots)
        c1x1, c1y1, c1x2, c1y2 = px(24), py(148), px(312), py(250)
        img = draw_row(img, c1x1, c1y1, c1x2, c1y2)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(168)), "Color" if is_en else "灯光色", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")

        # Live color swatch dot
        cr, cg, cb = _hex_rgb(state.light_color_hex)
        sr = int(round(7.5 * u))
        scx, scy = px(136), py(168)
        d.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=(cr, cg, cb, 255), outline=(255, 255, 255, 190), width=2)

        hx1, hy1, hx2, hy2 = add_hit("edit_hex", 150, 155, 228, 181)
        img = draw_pill(img, hx1, hy1, hx2, hy2, state.light_color_hex.upper(), _font(("consola.ttf", "segoeui.ttf"), int(round(10.5 * u))), hovered=(state.hover_id == "edit_hex"))

        pkx1, pky1, pkx2, pky2 = add_hit("open_picker", 235, 155, 298, 181)
        img = draw_pill(img, pkx1, pky1, pkx2, pky2, "Pick" if is_en else "调色盘", f_sm, hovered=(state.hover_id == "open_picker"))

        # Row 2 inside Color card: 6 preset dots + Save '+' pill
        d = ImageDraw.Draw(img, "RGBA")
        dot_x = 42.0
        for idx, hv in enumerate(state.light_presets[:6]):
            r1, r2, r3, r4 = add_hit(f"preset_{idx}", dot_x - 11, 189, dot_x + 11, 211)
            pr, pg, pb = _hex_rgb(hv)
            dcx, dcy = (r1 + r3) // 2, (r2 + r4) // 2
            dr = int(round(7.2 * u))
            if hv.lower() == state.light_color_hex.lower():
                rr = dr + int(round(3 * u))
                d.ellipse([dcx - rr, dcy - rr, dcx + rr, dcy + rr], outline=(255, 255, 255, 235), width=2)
            d.ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr], fill=(pr, pg, pb, 255))
            dot_x += 28.0

        svx1, svy1, svx2, svy2 = add_hit("save_color", 242, 188, 298, 212)
        img = draw_pill(img, svx1, svy1, svx2, svy2, "+ Save" if is_en else "+ 收藏", f_sm, hovered=(state.hover_id == "save_color"))

        # Row 3 inside Color card: Saved custom colors (left-click apply, right-click delete)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(232)), "Saved" if is_en else "已保存", fill=(220, 226, 238, 235), font=f_sm, anchor="lm")
        sx = 94.0
        for idx, hv in enumerate(state.saved_colors[:7]):
            r1, r2, r3, r4 = add_hit(f"saved_{idx}", sx - 10, 222, sx + 10, 242)
            pr, pg, pb = _hex_rgb(hv)
            dcx, dcy = (r1 + r3) // 2, (r2 + r4) // 2
            dr = int(round(6.6 * u))
            if hv.lower() == state.light_color_hex.lower():
                rr = dr + int(round(2.8 * u))
                d.ellipse([dcx - rr, dcy - rr, dcx + rr, dcy + rr], outline=(255, 255, 255, 235), width=2)
            d.ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr], fill=(pr, pg, pb, 255), outline=(255, 255, 255, 100), width=1)
            sx += 26.0
        if not state.saved_colors:
            d.text((px(94), py(232)), "--", fill=(160, 168, 182, 140), font=f_sm, anchor="lm")

        # Card 3: Brightness Slider + Auto Pill
        img = draw_row(img, px(24), py(258), px(312), py(322))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(278)), "Brightness" if is_en else "光晕亮度", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        d.text((px(296), py(278)), f"{round(state.edge_intensity * 100)}%", fill=(255, 255, 255, 255), font=f_val, anchor="rm")
        abx1, aby1, abx2, aby2 = add_hit("toggle_auto_bright", 196, 266, 256, 290)
        img = draw_pill(img, abx1, aby1, abx2, aby2, "Auto" if is_en else "自适应", f_sm, active=state.auto_brightness, hovered=(state.hover_id == "toggle_auto_bright"))

        # Interactive brightness bar
        sl_ratio = max(0.0, min(1.0, (state.edge_intensity - 0.15) / 0.85))
        img = _draw_bar(img, px(38), py(301), px(298), py(311), max(0.08, sl_ratio), alert=False)
        slider_rect = (
            int(round((BASE_PAD + 34) * s)),
            int(round((BASE_PAD + 291) * s)),
            int(round((BASE_PAD + 302) * s)),
            int(round((BASE_PAD + 321) * s)),
        )
        hits["bright_slider"] = slider_rect

        # Row 4: Smart Silence toggle (clean single line, ZERO subtitle!)
        rx1, ry1, rx2, ry2 = add_hit("toggle_silence", 24, 330, 312, 372)
        img = draw_row(img, rx1, ry1, rx2, ry2, hov=(state.hover_id == "toggle_silence"))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), (ry1 + ry2) // 2), "Meeting / Game Silence" if is_en else "会议 / 游戏智能静默", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        img = _draw_switch(img, px(298), (ry1 + ry2) // 2, state.smart_silence, u)

        # Row 5: Flow Pause Gate toggle (clean single line, ZERO subtitle!)
        fx1, fy1, fx2, fy2 = add_hit("toggle_flow", 24, 380, 312, 422)
        img = draw_row(img, fx1, fy1, fx2, fy2, hov=(state.hover_id == "toggle_flow"))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), (fy1 + fy2) // 2), "Flow Pause Detection" if is_en else "心流停顿检测", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        img = _draw_switch(img, px(298), (fy1 + fy2) // 2, state.flow_gate, u)

        # Bottom CTA: Preview Vertical Glass Edge Blade
        px1, py1, px2, py2 = add_hit("toggle_preview", 24, 432, 312, 478)
        p_txt = ("Stop Preview" if is_en else "关闭预览") if state.preview_high else ("Preview Edge Blade" if is_en else "预览侧边光刃")
        img = draw_pill(img, px1, py1, px2, py2, p_txt, f_cta, hovered=(state.hover_id == "toggle_preview"), variant="champagne" if state.preview_high else "cta")

    # ================================================================ #
    # VIEW 2: SETTINGS -> TRENDS (Zero clutter!)
    # ================================================================ #
    elif state.view == "trends":
        # 3 Mini KPI Glass Cards
        kpis = [
            ("Samples" if is_en else "样本", str(state.sample_count)),
            ("Blink" if is_en else "平均眨眼", f"{state.avg_blink:.1f}" if state.sample_count > 0 else "--"),
            ("Breaks" if is_en else "微休次数", str(state.breaks_done)),
        ]
        kw = 90.0
        kx = 24.0
        f_kpi = _font(("segoeui.ttf", "segoeuil.ttf"), int(round(22 * u)))
        for lbl, val in kpis:
            img = draw_row(img, px(kx), py(104), px(kx + kw), py(172))
            d = ImageDraw.Draw(img, "RGBA")
            kcx = px(kx + kw * 0.5)
            d.text((kcx, py(128)), val, fill=(255, 255, 255, 255), font=f_kpi, anchor="mm")
            d.text((kcx, py(154)), lbl, fill=(196, 204, 218, 190), font=f_sm, anchor="mm")
            kx += kw + 9.0

        # Minimalist Trajectory Glass Card
        img = draw_row(img, px(24), py(184), px(312), py(350))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(204)), "Fatigue Trend" if is_en else "疲劳轨迹", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        for by_val in (232, 276, 320):
            d.line([px(42), py(by_val), px(296), py(by_val)], fill=(255, 255, 255, 26), width=1)
        buckets = state.trend_buckets[-8:]
        if not buckets:
            d.text((px(168), py(276)), "No data yet" if is_en else "暂无监测数据", fill=(180, 188, 202, 160), font=f_sm, anchor="mm")
        else:
            n = len(buckets)
            span = 232.0 / max(1, n)
            for idx, b in enumerate(buckets):
                bx = 52.0 + idx * span + span * 0.5
                risk = max(0.0, min(100.0, float(b.get("risk_score", 0.0))))
                by_top = 320.0 - (risk / 100.0) * 86.0
                col = (242, 210, 148, 235) if risk >= state.high_threshold else (240, 244, 250, 225)
                d.line([px(bx), py(320), px(bx), py(by_top)], fill=col, width=max(4, int(round(4 * u))))
                rr = int(round(3.5 * u))
                d.ellipse([px(bx) - rr, py(by_top) - rr, px(bx) + rr, py(by_top) + rr], fill=col)

        # Single-row Threshold Feedback Card
        img = draw_row(img, px(24), py(362), px(312), py(414))
        d = ImageDraw.Draw(img, "RGBA")
        fb_txt = f"Offset {state.bias_offset:+.1f}" if is_en else f"阈值偏移 {state.bias_offset:+.1f}"
        d.text((px(38), py(388)), fb_txt, fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        ok1, ok2, ok3, ok4 = add_hit("fb_not_tired", 174, 374, 234, 402)
        img = draw_pill(img, ok1, ok2, ok3, ok4, "Fine" if is_en else "不累", f_sm, hovered=(state.hover_id == "fb_not_tired"))
        dr1, dr2, dr3, dr4 = add_hit("fb_eye_dry", 242, 374, 300, 402)
        img = draw_pill(img, dr1, dr2, dr3, dr4, "Dry" if is_en else "偏累", f_sm, hovered=(state.hover_id == "fb_eye_dry"))

        # Bottom CTA: Export CSV
        ex1, ey1, ex2, ey2 = add_hit("export_csv", 24, 430, 312, 478)
        img = draw_pill(img, ex1, ey1, ex2, ey2, "Export CSV" if is_en else "导出 CSV", f_cta, hovered=(state.hover_id == "export_csv"), variant="cta")

    # ================================================================ #
    # VIEW 3: SETTINGS -> CALIBRATION (Plain Blink ms & Distance cm, Zero Jargon!)
    # ================================================================ #
    elif state.view == "calib":
        # Clean Centered Hero Calibration Card
        img = draw_row(img, px(24), py(104), px(312), py(276))
        d = ImageDraw.Draw(img, "RGBA")
        f_big = _font(("segoeui.ttf", "segoeuil.ttf"), int(round(30 * u)))
        d.text((px(98), py(154)), f"{int(round(state.calib_blink_ms))} ms", fill=(255, 255, 255, 255), font=f_big, anchor="mm")
        d.text((px(98), py(188)), "Avg Blink" if is_en else "平均眨眼", fill=(196, 204, 218, 195), font=f_sm, anchor="mm")

        d.line([px(168), py(132), px(168), py(198)], fill=(255, 255, 255, 36), width=2)

        d.text((px(238), py(154)), f"{state.calib_dist_cm:.0f} cm", fill=(255, 255, 255, 255), font=f_big, anchor="mm")
        d.text((px(238), py(188)), "Distance" if is_en else "常用视距", fill=(196, 204, 218, 195), font=f_sm, anchor="mm")

        prog_txt = (
            (f"Calibrating {int(round(state.calib_progress * 100))}%" if is_en else f"校准中 {int(round(state.calib_progress * 100))}%")
            if state.calibrating
            else ("Baseline Ready" if is_en else "个人基线已就绪")
        )
        d.text((px(168), py(226)), prog_txt, fill=(224, 230, 240, 215), font=f_sm, anchor="mm")
        img = _draw_bar(img, px(44), py(244), px(292), py(254), state.calib_progress if state.calibrating else 1.0)

        # Row 2: Eyeglasses Comp Toggle (single clean row!)
        gx1, gy1, gx2, gy2 = add_hit("toggle_glasses", 24, 294, 312, 344)
        img = draw_row(img, gx1, gy1, gx2, gy2, hov=(state.hover_id == "toggle_glasses"))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), (gy1 + gy2) // 2), "Eyeglasses Comp" if is_en else "眼镜反光补偿", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        img = _draw_switch(img, px(298), (gy1 + gy2) // 2, state.glasses_comp, u)

        # Row 3: Alert Threshold Readout (single clean row!)
        img = draw_row(img, px(24), py(358), px(312), py(408))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(383)), "Alert Threshold" if is_en else "高疲劳触发阈值", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        d.text((px(296), py(383)), f"{int(round(state.high_threshold))}  ({state.bias_offset:+.1f})", fill=(232, 236, 244, 220), font=f_val, anchor="rm")

        # Bottom CTA: Start 10s Calibration
        cb1, cb2, cb3, cb4 = add_hit("start_calib", 24, 430, 312, 478)
        img = draw_pill(img, cb1, cb2, cb3, cb4, "10s Calibrate" if is_en else "开始 10 秒校准", f_cta, hovered=(state.hover_id == "start_calib"), variant="cta")

    # ================================================================ #
    # VIEW 4: SETTINGS -> SYSTEM (Zero clutter! Pure concise rows!)
    # ================================================================ #
    elif state.view == "system":
        # Row 1: Language (ZH / EN)
        img = draw_row(img, px(24), py(104), px(312), py(152))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(128)), "Language" if is_en else "界面语言", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        z1, z2, z3, z4 = add_hit("lang_zh", 184, 114, 238, 142)
        img = draw_pill(img, z1, z2, z3, z4, "中文", f_sm, active=(state.lang == "zh"), hovered=(state.hover_id == "lang_zh"))
        e1, e2, e3, e4 = add_hit("lang_en", 244, 114, 298, 142)
        img = draw_pill(img, e1, e2, e3, e4, "EN", f_sm, active=(state.lang == "en"), hovered=(state.hover_id == "lang_en"))

        # Row 2: Scene Mode (Office / Media / Night)
        img = draw_row(img, px(24), py(162), px(312), py(210))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(186)), "Scene" if is_en else "场景", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        scenes = [("办公", "Office" if is_en else "办公"), ("影音", "Media" if is_en else "影音"), ("夜间", "Night" if is_en else "夜间")]
        sx = 122.0
        for skey, slbl in scenes:
            a1, a2, a3, a4 = add_hit(f"scene_{skey}", sx, 172, sx + 54, 200)
            img = draw_pill(img, a1, a2, a3, a4, slbl, f_sm, active=(state.scene_mode == skey), hovered=(state.hover_id == f"scene_{skey}"))
            sx += 60.0

        # Row 3: Sensing Mode (Camera / Rhythm / Sim) + compact sim presets when Sim selected
        src_h = 84 if state.source_mode == "sim" else 48
        img = draw_row(img, px(24), py(220), px(312), py(220 + src_h))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(244)), "Mode" if is_en else "采集", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        modes = [("camera", "Cam" if is_en else "镜头"), ("rhythm", "Flow" if is_en else "节律"), ("sim", "Sim" if is_en else "演示")]
        mx = 122.0
        for mkey, mlbl in modes:
            a1, a2, a3, a4 = add_hit(f"src_{mkey}", mx, 230, mx + 54, 258)
            img = draw_pill(img, a1, a2, a3, a4, mlbl, f_sm, active=(state.source_mode == mkey), hovered=(state.hover_id == f"src_{mkey}"))
            mx += 60.0
        if state.source_mode == "sim":
            presets = [("normal", "Norm" if is_en else "正常"), ("mild", "Mild" if is_en else "轻度"), ("high", "High" if is_en else "高"), ("dark", "Dark" if is_en else "暗光")]
            px_p = 38.0
            for pkey, plbl in presets:
                a1, a2, a3, a4 = add_hit(f"sim_{pkey}", px_p, 268, px_p + 59, 294)
                img = draw_pill(img, a1, a2, a3, a4, plbl, f_sm, active=(state.sim_preset == pkey), hovered=(state.hover_id == f"sim_{pkey}"))
                px_p += 66.0

        y_off = 220 + src_h + 10

        # Row 4: Rest Chime + Test Pill + Toggle
        img = draw_row(img, px(24), py(y_off), px(312), py(y_off + 48))
        d = ImageDraw.Draw(img, "RGBA")
        cy = py(y_off + 24)
        d.text((px(38), cy), "Rest Chime" if is_en else "远眺提示音", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        t1, t2, t3, t4 = add_hit("test_chime", 190, y_off + 11, 244, y_off + 37)
        img = draw_pill(img, t1, t2, t3, t4, "Test" if is_en else "试听", f_sm, hovered=(state.hover_id == "test_chime"))
        add_hit("toggle_chime", 252, y_off + 6, 308, y_off + 42)
        img = _draw_switch(img, px(298), cy, state.rest_chime, u)
        y_off += 58

        # Row 5: Always On Top Toggle
        p1, p2, p3, p4 = add_hit("toggle_pin", 24, y_off, 312, y_off + 48)
        img = draw_row(img, p1, p2, p3, p4, hov=(state.hover_id == "toggle_pin"))
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), (p2 + p4) // 2), "Always On Top" if is_en else "窗口置顶", fill=(255, 255, 255, 255), font=f_lbl, anchor="lm")
        img = _draw_switch(img, px(298), (p2 + p4) // 2, state.always_on_top, u)

        # Bottom Action Row: Tray | Clear | Quit
        by1, by2 = 436, 476
        a1, a2, a3, a4 = add_hit("to_tray", 24, by1, 114, by2)
        img = draw_pill(img, a1, a2, a3, a4, "Tray" if is_en else "收至托盘", f_sm, hovered=(state.hover_id == "to_tray"))
        b1, b2, b3, b4 = add_hit("clear_data", 123, by1, 213, by2)
        img = draw_pill(img, b1, b2, b3, b4, "Clear" if is_en else "清空数据", f_sm, hovered=(state.hover_id == "clear_data"), variant="danger")
        q1, q2, q3, q4 = add_hit("quit_app", 222, by1, 312, by2)
        img = draw_pill(img, q1, q2, q3, q4, "Quit" if is_en else "退出", f_sm, hovered=(state.hover_id == "quit_app"), variant="danger")

    # ================================================================ #
    # VIEW 5: UNIFIED FROSTED-GLASS HSV COLOR PICKER (Replaces Ugly Win95 Dialog!)
    # ================================================================ #
    elif state.view == "picker":
        # 1) 2D Saturation x Value Frosted Color Pad (interactive drag!)
        svx1, svy1, svx2, svy2 = add_hit("sv_pad", 24, 66, 312, 266)
        sv_img = _build_sv_square_rgba(svx2 - svx1, svy2 - svy1, state.picker_h, int(round(14 * u)))
        _composite_patch(img, sv_img, svx1, svy1)
        d = ImageDraw.Draw(img, "RGBA")
        # Crisp luminous glass crosshair ring on SV pad
        kx = svx1 + int(round(max(0.0, min(1.0, state.picker_s)) * (svx2 - svx1)))
        ky = svy1 + int(round((1.0 - max(0.0, min(1.0, state.picker_v))) * (svy2 - svy1)))
        kr = int(round(8.5 * u))
        d.ellipse([kx - kr - 2, ky - kr - 2, kx + kr + 2, ky + kr + 2], outline=(10, 12, 18, 190), width=max(3, int(round(2.5 * u))))
        d.ellipse([kx - kr, ky - kr, kx + kr, ky + kr], outline=(255, 255, 255, 252), width=max(2, int(round(2.0 * u))))

        # 2) Full-Spectrum Hue Rainbow Capsule Bar (interactive drag!)
        hx1, hy1, hx2, hy2 = add_hit("hue_bar", 24, 282, 312, 300)
        hue_img = _get_hue_bar_rgba(hx2 - hx1, hy2 - hy1)
        _composite_patch(img, hue_img, hx1, hy1)
        d = ImageDraw.Draw(img, "RGBA")
        hkx = hx1 + int(round(max(0.0, min(1.0, state.picker_h)) * (hx2 - hx1)))
        hky = (hy1 + hy2) // 2
        hr = int(round(10 * u))
        h_rgb = tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(state.picker_h, 1.0, 1.0))
        d.ellipse([hkx - hr, hky - hr, hkx + hr, hky + hr], fill=(h_rgb[0], h_rgb[1], h_rgb[2], 255), outline=(255, 255, 255, 252), width=max(2, int(round(2.2 * u))))

        # 3) Live Preview Orb + #HEX Input Pill + Save Pill
        img = draw_row(img, px(24), py(316), px(312), py(414))
        d = ImageDraw.Draw(img, "RGBA")
        cr, cg, cb = _hex_rgb(state.light_color_hex)
        or_r = int(round(13 * u))
        ocx, ocy = px(48), py(342)
        d.ellipse([ocx - or_r, ocy - or_r, ocx + or_r, ocy + or_r], fill=(cr, cg, cb, 255), outline=(255, 255, 255, 220), width=2)

        ex1, ey1, ex2, ey2 = add_hit("edit_hex", 74, 327, 198, 357)
        img = draw_pill(img, ex1, ey1, ex2, ey2, state.light_color_hex.upper(), _font(("consola.ttf", "segoeui.ttf"), int(round(11.5 * u))), hovered=(state.hover_id == "edit_hex"))

        svb1, svb2, svb3, svb4 = add_hit("save_color", 206, 327, 298, 357)
        img = draw_pill(img, svb1, svb2, svb3, svb4, "+ Save" if is_en else "+ 收藏", f_sm, hovered=(state.hover_id == "save_color"))

        # Saved custom color dots row inside Picker (left-click jump, right-click remove)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((px(38), py(390)), "Saved" if is_en else "已保存", fill=(224, 230, 240, 235), font=f_sm, anchor="lm")
        sx = 94.0
        for idx, hv in enumerate(state.saved_colors[:7]):
            r1, r2, r3, r4 = add_hit(f"saved_{idx}", sx - 10, 380, sx + 10, 400)
            pr, pg, pb = _hex_rgb(hv)
            dcx, dcy = (r1 + r3) // 2, (r2 + r4) // 2
            dr = int(round(7.0 * u))
            if hv.lower() == state.light_color_hex.lower():
                rr = dr + int(round(2.8 * u))
                d.ellipse([dcx - rr, dcy - rr, dcx + rr, dcy + rr], outline=(255, 255, 255, 240), width=2)
            d.ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr], fill=(pr, pg, pb, 255), outline=(255, 255, 255, 110), width=1)
            sx += 26.0
        if not state.saved_colors:
            d.text((px(94), py(390)), "--", fill=(180, 188, 202, 165), font=f_sm, anchor="lm")

        # 4) Bottom CTA: Done (Apply & Return to Halo tab)
        dn1, dn2, dn3, dn4 = add_hit("picker_done", 24, 430, 312, 478)
        img = draw_pill(img, dn1, dn2, dn3, dn4, "Done" if is_en else "完成选色", f_cta, hovered=(state.hover_id == "picker_done"), variant="cta")

    # Optional subtle frosted toast pill at bottom of card
    if state.toast_text:
        tw_est = min(280, max(120, len(state.toast_text) * 14 + 34))
        tx1 = (BASE_CARD_W - tw_est) * 0.5
        img = draw_pill(img, px(tx1), py(454), px(tx1 + tw_est), py(482), state.toast_text, f_sm, active=True)

    # Guarantee zero alpha hole-punching anywhere inside the frosted glass body
    img.putalpha(ImageChops.lighter(img.getchannel("A"), shell_alpha))
    base_rgba = img.resize((win_w, win_h), Image.Resampling.LANCZOS)
    arr = np.asarray(base_rgba, dtype=np.uint16)
    a = arr[..., 3]
    base_bgra = np.empty(arr.shape, dtype=np.uint8)
    base_bgra[..., 0] = ((arr[..., 2] * a + 127) // 255).astype(np.uint8)
    base_bgra[..., 1] = ((arr[..., 1] * a + 127) // 255).astype(np.uint8)
    base_bgra[..., 2] = ((arr[..., 0] * a + 127) // 255).astype(np.uint8)
    base_bgra[..., 3] = a.astype(np.uint8)

    if len(_CONTENT_1X_CACHE) >= 12:
        _CONTENT_1X_CACHE.clear()
    _CONTENT_1X_CACHE[dkey] = (base_rgba, base_bgra, hits, slider_rect)

    return _apply_1x_hover_fast(base_rgba, base_bgra, hits, state), hits, slider_rect


def render_rest_countdown_bgra(
    remaining: int,
    total: int = 60,
    lang: str = "zh",
    scale: float = 1.32,
    hover_close: bool = False,
    glass_theme: str = DEFAULT_GLASS_THEME,
) -> tuple[np.ndarray, int, int, tuple[int, int, int, int]]:
    """Render the 60s Far-Gaze Rest Countdown in the EXACT same frosted-glass theme."""
    s = scale
    ss = 2
    u = s * ss
    cw = int(round(272 * s))
    ch = int(round(304 * s))
    pad = int(round(18 * s))
    win_w, win_h = cw + 2 * pad, ch + 2 * pad
    img = render_frosted_shell_2x(cw, ch, pad, radius=24, glass_theme=glass_theme).copy()
    rest_shell_alpha = img.getchannel("A")
    rest_tint = get_glass_theme(glass_theme)

    def px(bx: float) -> int:
        return int(round((18 + bx) * u))

    def py(by: float) -> int:
        return int(round((18 + by) * u))

    is_en = lang == "en"
    draw = ImageDraw.Draw(img, "RGBA")
    cx = px(136)

    f_title = _font(("msyh.ttc", "segoeui.ttf"), int(round(14 * u)))
    draw.text((cx, py(36)), f"{total}s Far-Gaze" if is_en else f"{total} 秒远眺", fill=(255, 255, 255, 255), font=f_title, anchor="mm")

    # Analytical 2x supersampled Polar SDF circular progress ring (exact round caps, zero Pillow wide-arc artifacts)
    rcy = py(142)
    rr = 62.0 * u
    hw = max(2.2, 2.2 * u)
    glow_sig = max(4.0, 3.6 * u)
    margin = int(math.ceil(rr + hw + glow_sig * 3.0)) + 2
    bx1 = max(0, cx - margin)
    by1 = max(0, rcy - margin)
    bx2 = min(img.width, cx + margin + 1)
    by2 = min(img.height, rcy + margin + 1)
    oy, ox = np.ogrid[by1:by2, bx1:bx2]
    dx = (ox - cx).astype(np.float32)
    dy = (oy - rcy).astype(np.float32)
    r_dist = np.hypot(dx, dy)

    # 1) Full 360-deg subtle frosted background track
    track_d = np.abs(r_dist - rr) - hw
    track_cov = np.clip(0.5 - track_d / 1.4, 0.0, 1.0)
    ring_a = track_cov * (48.0 / 255.0)

    # 2) Exact clockwise active progress arc from 12 o'clock with circular round caps & matched outer glow
    ratio = max(0.0, min(1.0, float(remaining) / max(1.0, float(total))))
    if ratio > 0.002:
        if ratio >= 0.999:
            center_d = np.abs(r_dist - rr)
        else:
            sweep = 2.0 * math.pi * ratio
            theta = np.arctan2(dx, -dy)
            theta = np.where(theta < 0.0, theta + 2.0 * math.pi, theta)
            d_start = np.hypot(dx, dy + rr)
            ex = rr * math.sin(sweep)
            ey = -rr * math.cos(sweep)
            d_end = np.hypot(dx - ex, dy - ey)
            center_d = np.where(theta <= sweep, np.abs(r_dist - rr), np.minimum(d_start, d_end))
        arc_d = center_d - hw
        glow_a = np.exp(-((np.maximum(0.0, arc_d) / glow_sig) ** 1.55)) * (118.0 / 255.0)
        core_a = np.clip(0.5 - arc_d / 1.4, 0.0, 1.0)
        # Porter-Duff screen/over composition of track -> glow -> pure-white core
        ring_a = 1.0 - (1.0 - ring_a) * (1.0 - glow_a) * (1.0 - core_a)

    patch_h, patch_w = by2 - by1, bx2 - bx1
    ring_rgba = np.empty((patch_h, patch_w, 4), dtype=np.uint8)
    ring_rgba[..., 0] = 255
    ring_rgba[..., 1] = 255
    ring_rgba[..., 2] = 255
    ring_rgba[..., 3] = np.clip(ring_a * 255.0, 0.0, 255.0).astype(np.uint8)
    _composite_patch(img, Image.fromarray(ring_rgba, mode="RGBA"), bx1, by1)
    draw = ImageDraw.Draw(img, "RGBA")

    f_num = _font(("segoeui.ttf", "segoeuil.ttf"), int(round(44 * u)))
    draw.text((cx, rcy - int(round(4 * u))), str(max(0, remaining)), fill=(255, 255, 255, 255), font=f_num, anchor="mm")
    f_hint = _font(("msyh.ttc", "segoeui.ttf"), int(round(10.5 * u)))
    draw.text((cx, rcy + int(round(30 * u))), "Look 20 ft away" if is_en else "望向 6 米外", fill=(255, 255, 255, 245), font=f_hint, anchor="mm")

    # Frosted pearlescent '提前结束 / Close' pill button
    bx1, by1, bx2, by2 = px(66), py(236), px(206), py(274)
    img = _draw_glass_pill(img, bx1, by1, bx2, by2, "Close" if is_en else "提前结束", _font(("msyh.ttc", "segoeui.ttf"), int(round(11.5 * u))), hovered=hover_close, theme_tint=rest_tint)
    close_hit = (
        int(round((18 + 66) * s)),
        int(round((18 + 236) * s)),
        int(round((18 + 206) * s)),
        int(round((18 + 274) * s)),
    )
    img.putalpha(ImageChops.lighter(img.getchannel("A"), rest_shell_alpha))
    return rgba_2x_to_bgra(img, win_w, win_h), win_w, win_h, close_hit
