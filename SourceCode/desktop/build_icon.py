"""Build multi-resolution Windows .ico & 256px RGBA PNG app icons for Glint (Edge Halo Pearl)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "SourceCode" / "desktop" / "assets"
SOURCE_IMG = ASSET_DIR / "glint_icon_source.jpg"


def build_edge_halo_icon(source_path: Path = SOURCE_IMG) -> Image.Image:
    """Extract the Edge Halo Pearl frosted squircle with an exact superellipse anti-aliased alpha mask."""
    im = Image.open(source_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)

    cx, cy = 511.5, 511.5
    radius = 286.5
    power = 4.58
    pad_crop = 16
    x0, y0 = int(round(cx - radius - pad_crop)), int(round(cy - radius - pad_crop))
    x1, y1 = int(round(cx + radius + pad_crop)), int(round(cy + radius + pad_crop))

    crop = arr[y0:y1, x0:x1]
    ch, cw, _ = crop.shape
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    nx = np.abs(xx - (cx - x0)) / radius
    ny = np.abs(yy - (cy - y0)) / radius
    dist = np.power(np.power(nx, power) + np.power(ny, power), 1.0 / power)

    edge_w = 2.2 / radius
    alpha = np.clip((1.0 - dist) / edge_w + 0.5, 0.0, 1.0)
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)

    rgba = np.concatenate([crop, (alpha * 255.0)[..., None]], axis=-1).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA").resize((256, 256), Image.Resampling.LANCZOS)


def main() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    icon_256 = build_edge_halo_icon()
    png_path = ASSET_DIR / "glint_256.png"
    ico_path = ASSET_DIR / "glint.ico"
    icon_256.save(png_path)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    icon_256.save(ico_path, format="ICO", sizes=sizes)
    print(f"Built {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
