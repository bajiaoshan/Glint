"""Verify V0.2.1 minimalist hairline iOS UI and capture HD before/after figures."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PROTO_URL = (ROOT / "SourceCode" / "prototype_v02" / "index.html").as_uri()
FIG_DIR = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

CAPTURES = [
    ("v02_1_00_stage_emerald.png", "monitor-mild", "dark", "emerald", None),
    ("v02_1_01_monitor_normal.png", "monitor-normal", "dark", "emerald", ".iphone-shell"),
    ("v02_1_02_monitor_glow.png", "monitor-mild", "dark", "emerald", ".iphone-shell"),
    ("v02_1_03_micro_break_sheet.png", "monitor-sheet", "dark", "emerald", ".iphone-shell"),
    ("v02_1_04_guided_rest.png", "monitor-rest", "dark", "emerald", ".iphone-shell"),
    ("v02_1_05_calibration.png", "calibration", "dark", "emerald", ".iphone-shell"),
    ("v02_1_06_insights.png", "insights", "dark", "emerald", ".iphone-shell"),
    ("v02_1_07_settings_glacier_light.png", "settings", "light", "glacier", ".iphone-shell"),
]


def main() -> None:
    errors: list[str] = []
    with sync_playwright() as p:
        browser = None
        for ch in ("chrome", "msedge"):
            try:
                browser = p.chromium.launch(
                    channel=ch,
                    args=["--disable-gpu", "--disable-crash-reporter", "--no-sandbox"],
                )
                break
            except Exception:
                continue
        if browser is None:
            raise RuntimeError("Could not launch Chrome or Edge.")
        ctx = browser.new_context(viewport={"width": 1160, "height": 940}, device_scale_factor=2)
        page = ctx.new_page()
        page.on("pageerror", lambda err: errors.append(f"PAGEERROR: {err}"))
        page.on("console", lambda m: errors.append(f"CONSOLE_ERR: {m.text}") if m.type == "error" else None)

        # Functional smoke test: toggle accent, open micro-break sheet, dismiss via not-tired
        page.goto(PROTO_URL, wait_until="networkidle")
        page.click("#consoleSwatches [data-color='glacier']")
        assert page.evaluate("document.documentElement.getAttribute('data-accent')") == "glacier"
        page.click("#consoleSwatches [data-color='emerald']")
        page.click("#btnTriggerBreak")
        page.wait_for_timeout(320)
        assert page.locator("#sheetBackdrop.open").is_visible()
        page.click("#btnNotTired")
        page.wait_for_timeout(280)
        assert not page.locator("#sheetBackdrop.open").is_visible()

        for fname, state, theme, accent, sel in CAPTURES:
            url = f"{PROTO_URL}?state={state}&theme={theme}&accent={accent}"
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(380)
            out = FIG_DIR / fname
            if sel:
                page.locator(sel).screenshot(path=str(out))
            else:
                page.screenshot(path=str(out), full_page=False)
            print(f"SAVED: {out.name} ({out.stat().st_size} bytes)")

        browser.close()

    if errors:
        raise RuntimeError("\n".join(errors))
    print("V0.2.1 MINIMALIST UI VERIFIED WITH ZERO ERRORS.")


if __name__ == "__main__":
    main()
