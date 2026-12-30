"""Verify exact Python-vs-JS ML inference parity and standalone Cloudflare Pages bundle E2E."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import joblib
import pandas as pd
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CF_DIR = ROOT / "Executable" / "cloudflare_pages"
MODEL_PATH = ROOT / "SourceCode" / "ml" / "models" / "glint_fatigue_model.joblib"
BASE_URL = "http://127.0.0.1:8019"

TEST_CASES = {
    "normal": {"blink_rate_1m": 15.5, "incomplete_blink_ratio": 0.14, "perclos_1m": 0.06, "mean_blink_dur_ms": 155.0, "ear_ratio_to_baseline": 0.99, "viewing_dist_cm": 36.0, "continuous_screen_min": 11.0, "head_pitch_deg": 22.0},
    "mild": {"blink_rate_1m": 7.0, "incomplete_blink_ratio": 0.38, "perclos_1m": 0.17, "mean_blink_dur_ms": 225.0, "ear_ratio_to_baseline": 0.87, "viewing_dist_cm": 26.0, "continuous_screen_min": 24.0, "head_pitch_deg": 35.0},
    "high": {"blink_rate_1m": 4.5, "incomplete_blink_ratio": 0.56, "perclos_1m": 0.28, "mean_blink_dur_ms": 275.0, "ear_ratio_to_baseline": 0.79, "viewing_dist_cm": 22.0, "continuous_screen_min": 34.0, "head_pitch_deg": 41.0},
}


def main() -> None:
    py_model = joblib.load(MODEL_PATH)
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8019", "--bind", "127.0.0.1", "--directory", str(CF_DIR)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    time.sleep(0.8)
    try:
        errors: list[str] = []
        parity = {}
        with sync_playwright() as p:
            browser = None
            for ch in ("chrome", "msedge"):
                try:
                    browser = p.chromium.launch(channel=ch, args=["--disable-gpu", "--disable-crash-reporter", "--no-sandbox"])
                    break
                except Exception:
                    continue
            if browser is None:
                raise RuntimeError("No Chrome/Edge available.")
            page = browser.new_page(viewport={"width": 1160, "height": 940})
            page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
            page.on("console", lambda m: errors.append(f"CONSOLE_ERR: {m.text}") if m.type == "error" else None)

            page.goto(BASE_URL, wait_until="networkidle")
            page.wait_for_timeout(300)

            # 1. Numerical parity: pure JS LocalBackend vs Python scikit-learn
            for name, feats in TEST_CASES.items():
                py_prob = float(py_model.predict_proba(pd.DataFrame([feats]))[0, 1])
                js_res = page.evaluate(
                    "(f) => window.__GLINT_LOCAL_BACKEND__.predict({ features: f, confidence: 0.92, scene_mode: '阅读', persist: false })",
                    feats,
                )
                diff = abs(py_prob - float(js_res["raw_prob"]))
                parity[name] = {"py_prob": round(py_prob, 6), "js_prob": js_res["raw_prob"], "abs_diff": round(diff, 8)}
                assert diff < 1e-5, f"Parity mismatch on {name}: {diff}"

            # 2. Interactive UI checks (Video mode + high risk mini pill + pause sheet + clear sheet)
            page.click("#dockViewVideo")
            page.click("#dockSimHigh")
            page.wait_for_timeout(300)
            assert page.locator("#videoFloatPill.show").is_visible(), "Floating mini pill did not show"
            assert not page.locator("#sheetBackdrop.open").is_visible(), "Sheet should not block playing video"
            page.click("#btnVideoPlayPause")
            page.wait_for_timeout(350)
            assert page.locator("#sheetBackdrop.open").is_visible(), "Sheet did not open on pause"
            page.click("#btnNotTired")
            page.wait_for_timeout(250)
            assert not page.locator("#sheetBackdrop.open").is_visible()

            browser.close()

        assert not errors, "Cloudflare bundle errors:\n" + "\n".join(errors)
        print(json.dumps({"cloudflare_bundle_verified": True, "parity": parity, "errors": 0}, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
