"""Automated verification and HD screenshot capture for Glint V0.2 iOS prototype."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PROTO_URL = (ROOT / "SourceCode" / "prototype_v02" / "index.html").as_uri()
FIG_DIR = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

CAPTURES = [
    ("v02_01_onboarding.png", "onboarding", "dark", ".iphone-shell"),
    ("v02_02_monitor_normal.png", "monitor-normal", "dark", ".iphone-shell"),
    ("v02_03_monitor_mild_glow.png", "monitor-mild", "dark", ".iphone-shell"),
    ("v02_04_monitor_sheet.png", "monitor-sheet", "dark", ".iphone-shell"),
    ("v02_05_monitor_rest_20s.png", "monitor-rest", "dark", ".iphone-shell"),
    ("v02_06_monitor_lowlight.png", "monitor-lowlight", "dark", ".iphone-shell"),
    ("v02_07_insights_model.png", "insights", "dark", ".iphone-shell"),
    ("v02_08_settings_light.png", "settings", "light", ".iphone-shell"),
    ("v02_00_desktop_stage_overview.png", "monitor-mild", "dark", None),
]


def main() -> None:
    errors: list[str] = []
    with sync_playwright() as p:
        browser = None
        for kwargs in [{"channel": "msedge"}, {"channel": "chrome"}, {}]:
            try:
                browser = p.chromium.launch(**kwargs)
                break
            except Exception:
                continue
        if browser is None:
            raise RuntimeError("No Chromium/Edge browser available for Playwright.")
        context = browser.new_context(viewport={"width": 1200, "height": 940}, device_scale_factor=2)
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(f"PAGEERROR: {err}"))
        page.on("console", lambda msg: errors.append(f"CONSOLE_ERR: {msg.text}") if msg.type == "error" else None)

        # Interactive smoke test on onboarding -> calibration -> monitor -> sheet -> snooze
        page.goto(PROTO_URL, wait_until="networkidle")
        page.click("#btnNoCamMode")
        page.wait_for_timeout(200)
        assert page.locator("#view-monitor.active").is_visible(), "Monitor view did not activate"
        page.click("#btnSimSheet")
        page.wait_for_timeout(350)
        assert page.locator("#sheetBackdrop.open").is_visible(), "Bottom sheet did not open"
        page.click("#btnSnooze")
        page.wait_for_timeout(300)
        assert not page.locator("#sheetBackdrop.open").is_visible(), "Bottom sheet did not close"

        # Capture all report figures cleanly
        for filename, state, theme, selector in CAPTURES:
            url = f"{PROTO_URL}?state={state}&theme={theme}"
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(450)
            out_path = FIG_DIR / filename
            if selector:
                page.locator(selector).screenshot(path=str(out_path))
            else:
                page.screenshot(path=str(out_path), full_page=False)
            print(f"SAVED: {out_path.name} ({out_path.stat().st_size} bytes)")

        browser.close()

    if errors:
        raise RuntimeError("Prototype verification errors:\n" + "\n".join(errors))
    print("ALL V0.2 PROTOTYPE CHECKS PASSED WITH ZERO ERRORS.")


if __name__ == "__main__":
    main()
