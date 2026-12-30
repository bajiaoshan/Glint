"""Glint V1.0 — End-to-End API, Inference Latency Benchmark & Live Browser QA."""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "docs" / "figures"
BENCH_OUT = ROOT / "SourceCode" / "ml" / "outputs" / "v10_qa_benchmark.json"
BASE_URL = "http://127.0.0.1:8011"


def req_json(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 200, f"Unexpected HTTP {resp.status} for {path}"
        return json.loads(resp.read().decode("utf-8"))


def wait_ready(timeout_s: float = 12.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            r = req_json("/api/health")
            if r.get("status") == "ok":
                return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("Glint V1.0 server did not become ready in time.")


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "SourceCode" / "backend" / "launch.py"), "--host", "127.0.0.1", "--port", "8011"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        wait_ready()
        results: dict = {"checks": []}

        # 1. Health & Model summary
        health = req_json("/api/health")
        assert health["privacy_mode"] == "local_only_zero_upload"
        summary = req_json("/api/model/summary")
        assert summary["dataset_protocol"]["subject_overlap"] == 0
        results["checks"].append({"name": "health_and_anti_leakage_protocol", "passed": True})

        # 2. Clear & Profile round-trip
        req_json("/api/data/clear", "POST", {})
        prof = req_json("/api/profile", "POST", {"accent_color": "emerald", "theme_mode": "dark", "baseline_ear": 0.29, "baseline_dist_cm": 34.0, "calibrated": 1})
        assert prof["accent_color"] == "emerald" and prof["calibrated"] == 1
        results["checks"].append({"name": "sqlite_profile_persistence", "passed": True})

        # 3. Risk monotonicity (normal < mild < high) & low-light confidence gating
        f_normal = {"blink_rate_1m": 16.0, "incomplete_blink_ratio": 0.14, "perclos_1m": 0.05, "mean_blink_dur_ms": 150.0, "ear_ratio_to_baseline": 1.0, "viewing_dist_cm": 36.0, "continuous_screen_min": 8.0, "head_pitch_deg": 20.0}
        f_mild = {"blink_rate_1m": 8.0, "incomplete_blink_ratio": 0.34, "perclos_1m": 0.15, "mean_blink_dur_ms": 215.0, "ear_ratio_to_baseline": 0.89, "viewing_dist_cm": 27.5, "continuous_screen_min": 22.0, "head_pitch_deg": 33.0}
        f_high = {"blink_rate_1m": 4.5, "incomplete_blink_ratio": 0.56, "perclos_1m": 0.28, "mean_blink_dur_ms": 275.0, "ear_ratio_to_baseline": 0.79, "viewing_dist_cm": 22.0, "continuous_screen_min": 34.0, "head_pitch_deg": 41.0}

        sess = req_json("/api/session/start", "POST", {"scene_mode": "阅读", "camera_mode": "qa_test"})
        sid = sess["session_id"]

        p_norm = req_json("/api/predict", "POST", {"session_id": sid, "features": f_normal, "confidence": 0.94, "persist": True})
        p_mild = req_json("/api/predict", "POST", {"session_id": sid, "features": f_mild, "confidence": 0.92, "persist": True})
        p_high = req_json("/api/predict", "POST", {"session_id": sid, "features": f_high, "confidence": 0.91, "persist": True})
        p_dark = req_json("/api/predict", "POST", {"session_id": sid, "features": f_high, "confidence": 0.38, "persist": True})

        assert p_norm["risk_score"] < p_mild["risk_score"] < p_high["risk_score"], (p_norm, p_mild, p_high)
        assert p_dark["state_band"] == "paused" and p_dark["risk_score"] is None
        results["checks"].append({
            "name": "risk_monotonicity_and_lowlight_gating",
            "passed": True,
            "scores": {"normal": p_norm["risk_score"], "mild": p_mild["risk_score"], "high": p_high["risk_score"]},
        })

        # 4. Human-in-the-loop calibration test
        fb = req_json("/api/feedback", "POST", {"session_id": sid, "feedback_type": "not_tired", "risk_at_feedback": p_high["risk_score"], "reasons": p_high["reasons"]})
        assert fb["bias_after"] == -4.5
        p_high_after = req_json("/api/predict", "POST", {"session_id": sid, "features": f_high, "confidence": 0.91, "persist": False})
        assert p_high_after["risk_score"] < p_high["risk_score"]
        req_json("/api/feedback", "POST", {"session_id": sid, "feedback_type": "rest_done", "risk_at_feedback": p_high["risk_score"], "reasons": p_high["reasons"]})
        results["checks"].append({
            "name": "human_in_the_loop_bias_calibration",
            "passed": True,
            "risk_before": p_high["risk_score"],
            "risk_after": p_high_after["risk_score"],
        })

        # 5. 50-call inference latency benchmark
        latencies = []
        for _ in range(50):
            r = req_json("/api/predict", "POST", {"session_id": sid, "features": f_mild, "confidence": 0.92, "persist": False})
            latencies.append(float(r["latency_ms"]))
        lat_sorted = sorted(latencies)
        results["inference_latency_ms"] = {
            "n_calls": len(latencies),
            "mean_ms": round(statistics.mean(latencies), 3),
            "p95_ms": round(lat_sorted[int(len(lat_sorted) * 0.95)], 3),
            "max_ms": round(max(latencies), 3),
        }

        # 6. Insights check
        ins = req_json("/api/insights")
        assert ins["sample_count"] >= 3 and ins["micro_breaks_done"] >= 1
        results["checks"].append({"name": "sqlite_insights_aggregation", "passed": True})

        # Reset bias cleanly before live browser capture
        req_json("/api/profile", "POST", {"bias_offset": 0.0})

        # 7. Live Browser E2E & V1.0 Screenshots
        browser_errors: list[str] = []
        with sync_playwright() as p:
            browser = None
            for ch in ("chrome", "msedge"):
                try:
                    browser = p.chromium.launch(channel=ch, args=["--disable-gpu", "--disable-crash-reporter", "--no-sandbox"])
                    break
                except Exception:
                    continue
            if browser is None:
                raise RuntimeError("No Chrome/Edge browser available.")
            ctx = browser.new_context(viewport={"width": 1160, "height": 940}, device_scale_factor=2)
            page = ctx.new_page()
            page.on("pageerror", lambda e: browser_errors.append(f"PAGEERROR: {e}"))
            page.on("console", lambda m: browser_errors.append(f"CONSOLE_ERR: {m.text}") if m.type == "error" else None)

            captures = [
                ("v10_01_live_stage_mild.png", "/?sim=mild", None),
                ("v10_02_live_high_sheet.png", "/?sim=high&sheet=1", ".iphone-shell"),
                ("v10_03_live_insights_real_ml.png", "/?sim=normal&tab=insights", ".iphone-shell"),
                ("v10_04_live_dark_pause.png", "/?sim=dark", ".iphone-shell"),
            ]
            for fname, query, sel in captures:
                page.goto(f"{BASE_URL}{query}", wait_until="networkidle")
                page.wait_for_timeout(650)
                out = FIG_DIR / fname
                if sel:
                    page.locator(sel).screenshot(path=str(out))
                else:
                    page.screenshot(path=str(out), full_page=False)
                print(f"CAPTURED: {fname}")

            browser.close()

        assert not browser_errors, "Browser errors:\n" + "\n".join(browser_errors)
        results["checks"].append({"name": "live_browser_zero_errors_and_captures", "passed": True})

        BENCH_OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(results, ensure_ascii=False, indent=2))
        print("ALL V1.0 E2E CHECKS PASSED.")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
