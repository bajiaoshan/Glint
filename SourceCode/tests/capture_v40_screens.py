"""Capture crisp high-DPI screenshots of Glint V4.0 compact desktop card UI."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from SourceCode.desktop.glint_desktop import GlintDesktopApp

FIG_DIR = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def grab_window(app: GlintDesktopApp, out_path: Path) -> None:
    app.root.update_idletasks()
    app.root.update()
    time.sleep(0.25)
    x = app.root.winfo_rootx()
    y = app.root.winfo_rooty()
    w = app.root.winfo_width()
    h = app.root.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    img.save(out_path)
    print(f"CAPTURED {out_path.name} ({img.size[0]}x{img.size[1]})")


def main() -> None:
    app = GlintDesktopApp(start_monitoring=True, initial_tab="home", force_sim="mild", enable_tray=False)
    # Center-ish topmost briefly so nothing covers it during capture
    app.root.attributes("-topmost", True)
    app.root.geometry("452x656+160+90")

    def run_sequence() -> None:
        # Step 1: Home (mild state populated)
        app.switch_tab("home")
        app.root.after(1100, step_home)

    def step_home() -> None:
        app._hide_toast()
        grab_window(app, FIG_DIR / "v40_desktop_home.png")
        app.switch_tab("light")
        app.root.after(450, step_light)

    def step_light() -> None:
        grab_window(app, FIG_DIR / "v40_desktop_light.png")
        app.switch_tab("trends")
        app.root.after(450, step_trends)

    def step_trends() -> None:
        grab_window(app, FIG_DIR / "v40_desktop_trends.png")
        app.switch_tab("settings")
        app.root.after(450, step_settings)

    def step_settings() -> None:
        grab_window(app, FIG_DIR / "v40_desktop_settings.png")
        app.shutdown()

    app.root.after(300, run_sequence)
    app.run()


if __name__ == "__main__":
    main()
