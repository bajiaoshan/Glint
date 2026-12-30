"""Glint V3.0 — Final Release E2E Verification & HD Capture Suite."""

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
BASE_URL = "http://127.0.0.1:8013"


def fetch(path: str, method: str = "GET", payload: dict | None = None) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8")


def wait_ready(timeout_s: float = 12.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            code, body = fetch("/api/health")
            if code == 200 and '"3.0.0"' in body:
                return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("Glint V3.0 server did not start in time.")


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "SourceCode" / "backend" / "launch.py"), "--host", "127.0.0.1", "--port", "8013"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        wait_ready()
        # 1. Verify LAN info & CSV export & bidirectional calibration
        code, lan_txt = fetch("/api/lan-info")
        assert code == 200 and "iphone_https_url" in lan_txt
        code, csv_txt = fetch("/api/data/export")
        assert code == 200 and "blink_rate_1m" in csv_txt
        fetch("/api/profile", "POST", {"bias_offset": 0.0})
        _, fb_up = fetch("/api/feedback", "POST", {"feedback_type": "eye_dry", "risk_at_feedback": 40.0, "reasons": ["主观眼干"]})
        assert json.loads(fb_up)["bias_after"] == 4.5
        _, fb_dn = fetch("/api/feedback", "POST", {"feedback_type": "not_tired", "risk_at_feedback": 75.0, "reasons": ["此刻不累"]})
        assert json.loads(fb_dn)["bias_after"] == 0.0

        # 2. Live Browser E2E + V3.0 release captures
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

            # Landscape video + high risk non-blocking pill
            page.goto(f"{BASE_URL}/?video=playing&sim=high", wait_until="networkidle")
            page.wait_for_timeout(450)
            page.click("#btnVideoOrient")
            page.wait_for_timeout(300)
            assert page.locator("#videoOverlay.landscape").is_visible()
            page.screenshot(path=str(FIG_DIR / "v30_01_full_stage_video_landscape.png"), full_page=False)

            # V3.0 Settings (CSV export + bidirectional calibration + 5 swatches)
            page.goto(f"{BASE_URL}/?tab=settings&theme=dark&accent=emerald", wait_until="networkidle")
            page.wait_for_timeout(450)
            page.locator(".iphone-shell").screenshot(path=str(FIG_DIR / "v30_02_settings_v30_release.png"))

            browser.close()

        assert not errors, "V3.0 Browser errors:\n" + "\n".join(errors)
        print(json.dumps({"v30_release_qa_passed": True, "errors": 0}, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
