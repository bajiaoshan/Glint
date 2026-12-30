"""Glint V2.0 — Full E2E Verification (Video Companion Mode, Action Sheet, Detail Drawer) & HD Captures."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "docs" / "figures"
BASE_URL = "http://127.0.0.1:8012"


def wait_ready(timeout_s: float = 12.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=3) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("Glint V2.0 server did not start in time.")


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "SourceCode" / "backend" / "launch.py"), "--host", "127.0.0.1", "--port", "8012"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        wait_ready()
        errors: list[str] = []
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
            ctx = browser.new_context(viewport={"width": 1160, "height": 940}, device_scale_factor=2)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
            page.on("console", lambda m: errors.append(f"CONSOLE_ERR: {m.text}") if m.type == "error" else None)

            # Interactive assertion 1: Video playing + high risk -> mini pill visible, bottom sheet NOT blocking
            page.goto(f"{BASE_URL}/?video=playing&sim=high", wait_until="networkidle")
            page.wait_for_timeout(550)
            assert page.locator("#videoOverlay.active").is_visible(), "Video overlay not active"
            assert page.locator("#videoFloatPill.show").is_visible(), "Non-blocking mini pill did not show while playing"
            assert not page.locator("#sheetBackdrop.open").is_visible(), "Bottom sheet must not block playing video"
            page.locator(".iphone-shell").screenshot(path=str(FIG_DIR / "v20_02_video_playing_float_pill.png"))

            # Interactive assertion 2: Pause video -> opportune breakpoint triggers Bottom Sheet
            page.click("#btnVideoPlayPause")
            page.wait_for_timeout(450)
            assert page.locator("#sheetBackdrop.open").is_visible(), "Bottom sheet did not open on video pause"
            assert not page.locator("#videoFloatPill.show").is_visible(), "Mini pill should hide when sheet opens"
            page.locator(".iphone-shell").screenshot(path=str(FIG_DIR / "v20_03_video_paused_sheet.png"))

            # Capture 3: Video mild glow (edge eye-care light in default emerald green)
            page.goto(f"{BASE_URL}/?video=playing&sim=mild", wait_until="networkidle")
            page.wait_for_timeout(550)
            assert page.locator("#peripheralGlow.state-mild").is_visible(), "Mild peripheral edge light did not activate"
            page.screenshot(path=str(FIG_DIR / "v20_01_video_mild_glow.png"), full_page=False)

            # Capture 4: Monitor dashboard with progressive disclosure detail drawer open + mild glow
            page.goto(f"{BASE_URL}/?sim=mild&detail=1", wait_until="networkidle")
            page.wait_for_timeout(550)
            assert page.locator("#detailDrawer.open").is_visible(), "Detail drawer did not open"
            page.locator(".iphone-shell").screenshot(path=str(FIG_DIR / "v20_04_monitor_detail_drawer.png"))

            # Capture 5: Settings iOS destructive clear confirm sheet (R1-P5 closure)
            page.goto(f"{BASE_URL}/?clear_sheet=1&theme=light&accent=emerald", wait_until="networkidle")
            page.wait_for_timeout(450)
            assert page.locator("#clearBackdrop.open").is_visible(), "Clear confirm Action Sheet did not open"
            page.locator(".iphone-shell").screenshot(path=str(FIG_DIR / "v20_05_clear_confirm_sheet.png"))

            browser.close()

        assert not errors, "V2.0 Browser errors:\n" + "\n".join(errors)
        print(json.dumps({"v20_e2e_passed": True, "captures": 5, "errors": 0}, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
