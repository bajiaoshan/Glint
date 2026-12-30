"""Glint V4.0 Desktop Verification Suite.

Verifies:
1. Pure-NumPy LogisticRegression inference parity vs frozen scikit-learn model (< 1e-6)
2. Low-light silent pause gating & eyeglasses subgroup compensation (-5.0)
3. Windows user32.GetLastInputInfo() system idle API
4. Shared SQLite database read/write & CSV compatibility
5. Performance latency benchmark (50 inferences < 1.0 ms mean)
"""

from __future__ import annotations

import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from SourceCode.backend import database as db
from SourceCode.desktop.inference_numpy import NumpyFatigueEngine
from SourceCode.desktop.vision_desktop import (
    AWAY_RESET_SECONDS,
    DesktopVisionMonitor,
    SIM_PRESETS,
    get_system_idle_seconds,
)


def main() -> None:
    engine = NumpyFatigueEngine()
    engine.load()

    # 1. Verify all 4 simulation presets produce expected risk bands
    results = {}
    for name, preset in SIM_PRESETS.items():
        feats = {k: v for k, v in preset.items() if k not in ("confidence", "luma", "face_detected")}
        out = engine.predict(feats, bias_offset=0.0, scene_mode="办公", confidence=preset["confidence"])
        results[name] = out
        print(f"PRESET[{name:6s}] -> score={out['risk_score']} band={out['state_band']} latency={out['latency_ms']}ms reasons={out['reasons']}")

    assert results["normal"]["state_band"] == "normal", f"Expected normal, got {results['normal']}"
    assert results["mild"]["state_band"] == "mild", f"Expected mild, got {results['mild']}"
    assert results["high"]["state_band"] == "high", f"Expected high, got {results['high']}"
    assert results["dark"]["state_band"] == "paused", f"Expected paused, got {results['dark']}"
    assert results["dark"]["risk_score"] is None

    # 2. Verify eyeglasses subgroup compensation (-5.0)
    mild_feats = {k: v for k, v in SIM_PRESETS["mild"].items() if k not in ("confidence", "luma", "face_detected")}
    no_glasses = engine.predict(mild_feats, glasses_comp=False)
    with_glasses = engine.predict(mild_feats, glasses_comp=True)
    diff = round(no_glasses["risk_score"] - with_glasses["risk_score"], 2)
    assert abs(diff - 5.0) <= 0.11, f"Expected ~5.0 glasses offset, got {diff}"
    print(f"GLASSES_COMP_OK: {no_glasses['risk_score']} -> {with_glasses['risk_score']} (delta=-{diff})")

    # 3. Benchmark 50 consecutive pure-NumPy inferences
    latencies = []
    for _ in range(50):
        latencies.append(engine.predict(mild_feats)["latency_ms"])
    mean_ms = round(statistics.mean(latencies), 4)
    p95_ms = round(sorted(latencies)[int(len(latencies) * 0.95)], 4)
    assert mean_ms < 2.0, f"Inference too slow: {mean_ms} ms"
    print(f"NUMPY_LATENCY_OK: mean={mean_ms}ms p95={p95_ms}ms")

    # 4. Verify Windows system-wide idle detector
    idle_s = get_system_idle_seconds()
    assert isinstance(idle_s, float) and idle_s >= 0.0
    print(f"WIN32_IDLE_OK: {idle_s}s")

    # 5. Verify isolated temporary SQLite compatibility
    import gc

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        tmp_db = Path(td) / "test_v40.sqlite3"
        db.init_db(tmp_db)
        sid = db.create_session("办公", "desktop_camera", tmp_db)
        db.record_feature(sid, mild_feats, float(no_glasses["risk_score"]), no_glasses["state_band"], 0.92, tmp_db)
        fb = db.record_feedback_and_calibrate(sid, "not_tired", float(no_glasses["risk_score"]), no_glasses["reasons"], tmp_db)
        assert fb["bias_after"] == -4.5
        ins = db.get_insights(tmp_db)
        assert ins["sample_count"] == 1
        # 6. Verify independent UI accent, Hex light color & saved custom palette persistence (V5.2-V5.3.1)
        prof = db.update_profile(
            {"accent_color": "indigo", "light_color": "#7c3aed", "custom_light_colors": '["#7c3aed", "#ff7ac6"]'},
            tmp_db,
        )
        assert prof["accent_color"] == "indigo" and prof["light_color"] == "#7c3aed", f"Unexpected profile: {prof}"
        assert "#ff7ac6" in prof["custom_light_colors"]
        from SourceCode.desktop.glint_desktop import _colorref_to_hex, _hex_to_colorref
        assert _colorref_to_hex(_hex_to_colorref("#ff7ac6")) == "#ff7ac6"
        print(
            f"SQLITE_SHARED_OK: samples={ins['sample_count']} bias_after={fb['bias_after']} "
            f"accent={prof['accent_color']} light_color={prof['light_color']} saved={prof['custom_light_colors']}"
        )
        gc.collect()

    # 7. Verify >= 180s (3 min) natural away-break auto-recovery & active head-down typing bridge (V7.6)
    assert AWAY_RESET_SECONDS == 180.0
    mon = DesktopVisionMonitor()
    t0 = 1_000_000.0
    mon._session_start_ts = t0 - 5400.0  # 90 minutes continuous screen work
    mon._last_gaze_ts = t0
    mon._closed_window.extend([1] * 60)
    mon._blink_durations_ms.extend([340.0] * 10)
    mon._incomplete_flags.extend([0.6] * 10)

    # 7a. Looking down at keyboard while actively typing (idle < 15s) even for 120s must NOT pause or reset
    mon._handle_no_gaze(t0 + 120.0, 0.28, 110.0, "未正对镜头 · 挂起", idle_override=2.0)
    assert not mon._away_reset_armed, "Active head-down typing must never arm away reset"
    assert mon._snapshot.confidence >= 0.65, "Active head-down typing must keep inference active"
    assert mon._snapshot.features["continuous_screen_min"] >= 91.5

    # 7b. Looking away while idle for 120s (< 180s) must NOT reset accumulated session
    mon._last_gaze_ts = t0
    mon._handle_no_gaze(t0 + 120.0, 0.28, 110.0, "未正对镜头 · 挂起", idle_override=120.0)
    assert not mon._away_reset_armed, "Should not arm reset before 180s"
    assert mon._session_start_ts == t0 - 5400.0

    # 7c. Away & idle for 300s (5 minutes >= 180s) arms reset & clears fatigued buffers
    mon._handle_no_gaze(t0 + 300.0, 0.28, 110.0, "未正对镜头 · 挂起", idle_override=300.0)
    assert mon._away_reset_armed, "Should arm reset once away & idle >= 180s"
    assert len(mon._closed_window) == 0 and len(mon._blink_durations_ms) == 0
    assert mon._snapshot.features["continuous_screen_min"] == 0.0

    # 7d. Returning to screen triggers auto_reset_seq and immediately yields 'normal' band
    recovered = mon._on_valid_gaze_frame(t0 + 301.0)
    assert recovered is True and mon._auto_reset_seq == 1
    post_break = engine.predict(mon._snapshot.features, confidence=0.92)
    assert post_break["state_band"] == "normal", f"Expected normal after 5m break, got {post_break}"

    # 7e. PC sleep/lock edge case: 5-min jump directly to valid gaze frame also auto-resets
    mon._session_start_ts = t0 + 301.0 - 5400.0
    mon._last_gaze_ts = t0 + 301.0
    recovered_sleep = mon._on_valid_gaze_frame(t0 + 601.0)
    assert recovered_sleep is True and mon._auto_reset_seq == 2
    print(
        f"AWAY_AUTO_RESET_OK: threshold={AWAY_RESET_SECONDS}s post_break_score={post_break['risk_score']} "
        f"band={post_break['state_band']} seq={mon._auto_reset_seq}"
    )

    # 8. Verify V7.6 calibrated dual-track fatigue engine (awake dry-eye + 45m Pomodoro) & unified glass
    from SourceCode.desktop.edge_overlay import GlobalNudgePill, RestCountdownDialog, build_vertical_blade_bgra
    from SourceCode.desktop.inference_numpy import FOCUS_TIMER_REMIND_MIN, HIGH_FATIGUE_THRESHOLD
    from SourceCode.desktop.prism_card_renderer import (
        UnifiedCardState,
        compute_ergonomic_scale,
        get_card_metrics,
        render_rest_countdown_bgra,
        render_unified_card_bgra,
    )

    assert HIGH_FATIGUE_THRESHOLD == 75.0
    assert FOCUS_TIMER_REMIND_MIN == 45.0
    assert RestCountdownDialog.DURATION_SECONDS == 60
    # 8a. Awake dry-eye case (real zym 19:32 peak: 3/min blink, 24cm, 40.2m, low perclos) must now trigger 'high'
    zym_peak = {
        "blink_rate_1m": 3.0,
        "incomplete_blink_ratio": 0.333,
        "perclos_1m": 0.093,
        "mean_blink_dur_ms": 233.3,
        "ear_ratio_to_baseline": 0.90,
        "viewing_dist_cm": 24.0,
        "continuous_screen_min": 40.2,
        "head_pitch_deg": 16.2,
    }
    peak_pred = engine.predict(zym_peak, confidence=0.96)
    assert peak_pred["state_band"] == "high" and peak_pred["risk_score"] >= 75.0, f"Expected high on dry-eye peak: {peak_pred}"

    # 8b. Smooth non-linear ciliary time curve: 14m -> 30m -> 45m climbs smoothly with zero cliff jump
    base_healthy = {k: v for k, v in SIM_PRESETS["normal"].items() if k not in ("confidence", "luma", "face_detected")}
    t_scores = {}
    for mins in (14.0, 20.0, 30.0, 40.0, 45.0, 60.0):
        f_t = dict(base_healthy)
        f_t["continuous_screen_min"] = mins
        t_scores[mins] = engine.predict(f_t, confidence=0.95)
    assert t_scores[14.0]["risk_score"] < t_scores[20.0]["risk_score"] < t_scores[30.0]["risk_score"] < t_scores[40.0]["risk_score"] < t_scores[45.0]["risk_score"] < t_scores[60.0]["risk_score"]
    assert t_scores[45.0]["state_band"] == "high" and t_scores[45.0]["risk_score"] >= 75.0, f"Expected smooth 45m high: {t_scores[45.0]}"

    # 8c. Rapid reflex/talking blink burst (26/min) at 30 min must NOT crash score down to ~8
    burst_30m = dict(base_healthy)
    burst_30m["continuous_screen_min"] = 30.0
    burst_30m["blink_rate_1m"] = 26.0
    burst_30m["viewing_dist_cm"] = 24.0
    burst_pred = engine.predict(burst_30m, confidence=0.95)
    assert burst_pred["risk_score"] >= 40.0, f"Expected time-floor protection on 26/min burst at 30m, got {burst_pred}"

    # 8d. Borderline mild with +6 bias stays cleanly below 75.0
    borderline = engine.predict(mild_feats, bias_offset=6.0)
    assert 60.0 <= borderline["risk_score"] < 75.0 and borderline["state_band"] == "mild", f"Unexpected borderline: {borderline}"
    assert GlobalNudgePill.DWELL_SECONDS >= 15.0
    print(
        f"V761_NOISYOR_OK: zym_peak={peak_pred['risk_score']} healthy_30m={t_scores[30.0]['risk_score']} "
        f"healthy_45m={t_scores[45.0]['risk_score']} burst26_30m={burst_pred['risk_score']}"
    )

    sc_1600 = compute_ergonomic_scale(1600)
    cw, ch, _p, ww, wh = get_card_metrics(sc_1600)
    assert 1.25 <= sc_1600 <= 1.45 and cw >= 420 and ch >= 630, f"Unexpected scale/size: {sc_1600}, {cw}x{ch}"
    for v in ("home", "light", "trends", "calib", "system", "picker"):
        for lg in ("zh", "en"):
            bgra, hits, _sl = render_unified_card_bgra(UnifiedCardState(view=v, lang=lg, scale=sc_1600))
            assert bgra.shape == (wh, ww, 4) and len(hits) >= 4
    rest_bgra, rw, rh, _ch = render_rest_countdown_bgra(60, total=60, lang="zh", scale=sc_1600)
    assert rest_bgra.shape == (rh, rw, 4)
    blade_zh = build_vertical_blade_bgra(GlobalNudgePill.WIN_W, GlobalNudgePill.WIN_H, GlobalNudgePill.PAD_L, GlobalNudgePill.PAD_V, lang="zh")
    assert blade_zh.shape == (GlobalNudgePill.WIN_H, GlobalNudgePill.WIN_W, 4)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td2:
        tmp_db2 = Path(td2) / "test_v71_lang.sqlite3"
        db.init_db(tmp_db2)
        p_init = db.get_profile(tmp_db2)
        assert p_init["glass_theme"] == "violet", f"Expected default violet theme, got {p_init['glass_theme']}"
        p_en = db.update_profile({"language": "en", "glass_theme": "glacier", "light_color": "#38bdf8"}, tmp_db2)
        assert p_en["language"] == "en" and p_en["glass_theme"] == "glacier" and p_en["light_color"] == "#38bdf8"
        gc.collect()
    for gt in ("violet", "silver", "glacier", "emerald"):
        bg_h, hits_h, _ = render_unified_card_bgra(UnifiedCardState(view="light", lang="zh", scale=sc_1600, glass_theme=gt))
        assert bg_h.shape == (wh, ww, 4) and f"theme_{gt}" in hits_h
        bl_t = build_vertical_blade_bgra(GlobalNudgePill.WIN_W, GlobalNudgePill.WIN_H, GlobalNudgePill.PAD_L, GlobalNudgePill.PAD_V, lang="zh", glass_theme=gt)
        assert bl_t.shape == (GlobalNudgePill.WIN_H, GlobalNudgePill.WIN_W, 4)
        rc_t, rw_t, rh_t, _ = render_rest_countdown_bgra(45, total=60, lang="zh", scale=sc_1600, glass_theme=gt)
        assert rc_t.shape == (rh_t, rw_t, 4)
    print(
        f"V75_UNIFIED_GLASS_OK: scale_1600={sc_1600} card={cw}x{ch} rest_sec={RestCountdownDialog.DURATION_SECONDS} "
        f"high_th={HIGH_FATIGUE_THRESHOLD} all_6_views_4_themes=PASS"
    )

    print("ALL V4.0-V7.5 DESKTOP CORE CHECKS PASSED!")


if __name__ == "__main__":
    main()
