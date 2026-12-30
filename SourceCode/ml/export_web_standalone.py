"""Export frozen scikit-learn LogisticRegression parameters & minimalist iOS app icons for Cloudflare Pages standalone deployment."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "SourceCode" / "ml" / "models" / "glint_fatigue_model.joblib"
META_PATH = ROOT / "SourceCode" / "ml" / "models" / "model_metadata.json"
CF_DIR = ROOT / "Executable" / "cloudflare_pages"
JS_DIR = CF_DIR / "src" / "js"
CSS_DIR = CF_DIR / "src" / "styles"
ICON_DIR = CF_DIR / "icons"

for d in (JS_DIR, CSS_DIR, ICON_DIR):
    d.mkdir(parents=True, exist_ok=True)


def render_ios_icon(size_px: int, out_path: Path) -> None:
    """Render a crisp minimalist obsidian + emerald hairline iOS app icon."""
    dpi = 100
    fig = plt.figure(figsize=(size_px / dpi, size_px / dpi), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.add_patch(Rectangle((0, 0), 100, 100, facecolor="#080a0d", edgecolor="none"))
    # Subtle outer emerald halo ring
    ax.add_patch(Circle((50, 50), 34, facecolor="none", edgecolor="#34d399", alpha=0.22, linewidth=size_px * 0.018))
    # Precision optical tick ring
    ax.add_patch(Circle((50, 50), 30, facecolor="none", edgecolor="#34d399", alpha=0.92, linewidth=size_px * 0.010))
    # Inner subtle hairline ring
    ax.add_patch(Circle((50, 50), 21, facecolor="none", edgecolor="#ffffff", alpha=0.22, linewidth=size_px * 0.005))
    # Center glint dot
    ax.add_patch(Circle((50, 50), 6.2, facecolor="#34d399", edgecolor="none"))

    fig.savefig(out_path, dpi=dpi)
    plt.close(fig)


def main() -> None:
    pipe = joblib.load(MODEL_PATH)
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))

    scaler = pipe.named_steps["scaler"]
    clf = pipe.named_steps["clf"]

    export_obj = {
        "selected_model": meta["selected_model"],
        "features": meta["features"],
        "feature_labels_zh": meta["feature_labels_zh"],
        "scaler_mean": [float(v) for v in scaler.mean_],
        "scaler_scale": [float(v) for v in scaler.scale_],
        "coef": [float(v) for v in clf.coef_[0]],
        "intercept": float(clf.intercept_[0]),
        "train_feature_stats": meta["train_feature_stats"],
        "permutation_importance": meta["permutation_importance"],
        "test_roc_auc": float(meta["test_metrics"][meta["selected_model"]]["roc_auc"]),
        "risk_bands": meta["risk_bands"],
    }

    weights_json_path = ROOT / "SourceCode" / "ml" / "models" / "model_weights.json"
    weights_json_path.write_text(json.dumps(export_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    js_code = (
        "// Auto-exported from SourceCode/ml/models/glint_fatigue_model.joblib\n"
        "// Exact numerical parity with Python scikit-learn LogisticRegression pipeline.\n"
        f"export const MODEL_WEIGHTS = {json.dumps(export_obj, ensure_ascii=False, indent=2)};\n"
    )
    (JS_DIR / "model_weights.js").write_text(js_code, encoding="utf-8")

    # Render iOS home screen icons (180x180 Apple Touch Icon, 192 & 512 PWA icons)
    render_ios_icon(180, ICON_DIR / "apple-touch-icon.png")
    render_ios_icon(192, ICON_DIR / "icon-192.png")
    render_ios_icon(512, ICON_DIR / "icon-512.png")

    print("EXPORTED model_weights.js AND iOS HOME SCREEN ICONS TO Executable/cloudflare_pages/")


if __name__ == "__main__":
    main()
