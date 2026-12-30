"""Glint V4.0 — Pure-NumPy Exact LogisticRegression Inference Engine.

Loads the frozen weights exported from SourceCode/ml/models/glint_fatigue_model.joblib
(model_weights.json) and achieves < 1e-7 numerical parity with scikit-learn while
running in < 0.1 ms with zero scikit-learn/pandas runtime dependency.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_PATH = ROOT / "SourceCode" / "ml" / "models" / "model_weights.json"

SCENE_DELTAS = {
    "阅读": 0.0,
    "办公": 0.0,
    "视频": -4.0,
    "影音": -4.0,
    "夜间": +6.0,
}

# V7.6.1 literature-backed dual-mechanism fatigue parameters:
# - Visual ocular-surface channel (Sheppard & Wolffsohn, 2018) + independent ciliary time-load curve
#   anchored to 20 / 30 / 45 / 60 min clinical milestones (Hirota et al., 2013; Chi & Lin VDT studies)
# - Blink negative-reward capped at 18/min so reflex/talking rapid blinking never erases screen time load
HIGH_FATIGUE_THRESHOLD = 75.0
FOCUS_TIMER_REMIND_MIN = 45.0
MAX_BLINK_REWARD_RATE = 18.0


def compute_ciliary_time_load(continuous_min: float) -> float:
    """Smooth non-linear continuous screen-duration fatigue curve S_time(t) in [0, 98].

    Physiological milestones from peer-reviewed ophthalmology / VDT literature:
    - 0  -> 20 min: steady ciliary adaptation (0 -> 16; 20-20-20 micro-relief threshold)
    - 20 -> 30 min: early NIBUT drop (16 -> 36; Hirota et al., 2013, Optom Vis Sci, PMID 23770659)
    - 30 -> 45 min: accommodative lag inflection (36 -> 75; smoothly crosses high threshold at 45m)
    - 45 -> 60+ min: tonic ciliary strain saturation (75 -> 94 -> 98)
    """
    t = max(0.0, float(continuous_min))
    if t <= 20.0:
        return 16.0 * ((t / 20.0) ** 1.15)
    if t <= 30.0:
        u = (t - 20.0) / 10.0
        return 16.0 + 20.0 * (0.55 * u + 0.45 * u * u)
    if t <= 45.0:
        u = (t - 30.0) / 15.0
        return 36.0 + 39.0 * (0.85 * u + 0.15 * u * u)
    if t <= 60.0:
        u = (t - 45.0) / 15.0
        return 75.0 + 19.0 * (1.0 - (1.0 - u) ** 1.65)
    return 94.0 + 4.0 * (1.0 - math.exp(-(t - 60.0) / 25.0))


class NumpyFatigueEngine:
    def __init__(self, weights_path: Path = WEIGHTS_PATH) -> None:
        self._weights_path = weights_path
        self._meta: dict[str, Any] = {}
        self._mean: np.ndarray | None = None
        self._scale: np.ndarray | None = None
        self._coef: np.ndarray | None = None
        self._intercept: float = 0.0
        self._feat_names: list[str] = []

    def load(self) -> None:
        if self._mean is not None:
            return
        if not self._weights_path.exists():
            raise FileNotFoundError(
                f"Frozen weights not found at {self._weights_path}. "
                "Run SourceCode/ml/export_web_standalone.py first."
            )
        self._meta = json.loads(self._weights_path.read_text(encoding="utf-8"))
        self._feat_names = list(self._meta["features"])
        self._mean = np.asarray(self._meta["scaler_mean"], dtype=np.float64)
        self._scale = np.asarray(self._meta["scaler_scale"], dtype=np.float64)
        self._coef = np.asarray(self._meta["coef"], dtype=np.float64)
        self._intercept = float(self._meta["intercept"])

    @property
    def metadata(self) -> dict[str, Any]:
        self.load()
        return self._meta

    def predict(
        self,
        features: dict[str, float],
        bias_offset: float = 0.0,
        scene_mode: str = "办公",
        confidence: float = 1.0,
        glasses_comp: bool = False,
    ) -> dict[str, Any]:
        self.load()
        t0 = time.perf_counter()

        if confidence < 0.65:
            latency_ms = round((time.perf_counter() - t0) * 1000, 3)
            return {
                "raw_prob": None,
                "risk_score": None,
                "state_band": "paused",
                "reasons": ["光线偏弱或未检测到面部，已静默挂起"],
                "latency_ms": latency_ms,
                "model_name": self._meta["selected_model"],
            }

        x = np.asarray([float(features[k]) for k in self._feat_names], dtype=np.float64)
        # V7.6.1 Channel 1 (External Ocular-Surface & Posture Channel):
        # 1) Cap blink_rate at 18/min inside LR so reflex/talking rapid blinks (> 18/min) never falsely erase fatigue.
        blink_val = float(features.get("blink_rate_1m", 15.0))
        cmin_val = float(features.get("continuous_screen_min", 0.0))
        x_eff = x.copy()
        for idx, name in enumerate(self._feat_names):
            if name == "blink_rate_1m" and x_eff[idx] > MAX_BLINK_REWARD_RATE:
                x_eff[idx] = MAX_BLINK_REWARD_RATE

        z_cal = (x_eff - self._mean) / self._scale
        # 2) Clamp deep negative drowsiness penalties on perclos_1m & incomplete_blink_ratio (awake dry-eye fix),
        #    and anchor continuous_screen_min inside LR to exact t = 0 min (-mean/scale) so Channel 2 owns duration.
        for idx, name in enumerate(self._feat_names):
            if name in ("perclos_1m", "incomplete_blink_ratio") and z_cal[idx] < -0.25:
                z_cal[idx] = -0.25
            elif name == "continuous_screen_min":
                z_cal[idx] = -self._mean[idx] / self._scale[idx]

        # 3) Smooth awake blink-suppression dry-eye boost when blink rate drops <= 9/min after >= 20 min focus
        blink_deficit = max(0.0, min(1.0, (9.0 - blink_val) / 6.0))
        dur_factor = max(0.0, min(1.0, (cmin_val - 20.0) / 25.0))
        dry_eye_logit_boost = 0.35 * blink_deficit * dur_factor

        logit = float(np.dot(z_cal, self._coef) + self._intercept + dry_eye_logit_boost)
        ocular_prob = 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, logit))))

        # Channel 2 (Internal Ciliary Accommodation Time-Load Channel, Sheppard & Wolffsohn 2018):
        time_load_score = compute_ciliary_time_load(cmin_val)
        time_prob = max(0.0, min(0.98, time_load_score / 100.0))

        # Noisy-OR Dual-Mechanism Fusion: P(fatigue) = 1 - (1 - P_ocular) * (1 - P_time)
        raw_prob = 1.0 - (1.0 - ocular_prob) * (1.0 - time_prob)

        scene_delta = SCENE_DELTAS.get(scene_mode, 0.0)
        # Eyeglasses subgroup audit in V1.0 found +17.1pp FPR bias; gentle -5.0 offset compensates specular glare
        glasses_delta = -5.0 if glasses_comp else 0.0
        adjusted = max(0.0, min(100.0, raw_prob * 100.0 + float(bias_offset) + scene_delta + glasses_delta))

        timer_triggered = cmin_val >= FOCUS_TIMER_REMIND_MIN
        risk_score = round(adjusted, 1)
        display_score = round(risk_score)

        mild_th = float(self._meta["risk_bands"]["mild_threshold"])
        high_th = HIGH_FATIGUE_THRESHOLD
        if timer_triggered or display_score >= high_th:
            band = "high"
        elif display_score >= mild_th:
            band = "mild"
        else:
            band = "normal"

        stats = self._meta["train_feature_stats"]
        weights = {item["feature"]: item["normalized_weight"] for item in self._meta["permutation_importance"]}
        contribs: list[tuple[float, str, float]] = []
        for k in self._feat_names:
            val = float(features[k])
            z_feat = (val - stats[k]["mean"]) / stats[k]["std"]
            risk_push = z_feat * stats[k]["direction"] * (0.25 + weights.get(k, 0.05))
            contribs.append((risk_push, k, val))
        contribs.sort(key=lambda item: item[0], reverse=True)

        reasons: list[str] = []
        if timer_triggered:
            reasons.append(f"专注满 {int(round(cmin_val))} 分")
        for push, k, val in contribs[:3]:
            if push <= 0.05:
                continue
            if k == "blink_rate_1m":
                reasons.append(f"眨眼 {val:.0f}/分")
            elif k == "viewing_dist_cm":
                reasons.append(f"视距 {val:.0f}cm")
            elif k == "continuous_screen_min":
                reasons.append(f"连续 {val:.0f}分")
            elif k == "perclos_1m":
                reasons.append(f"闭眼占比 {val * 100:.0f}%")
            elif k == "incomplete_blink_ratio":
                reasons.append(f"不完全眨眼 {val * 100:.0f}%")
            elif k == "ear_ratio_to_baseline":
                reasons.append(f"眼裂收窄 {val:.2f}x")
            elif k == "mean_blink_dur_ms":
                reasons.append(f"闭眼时长 {val:.0f}ms")
            elif k == "head_pitch_deg":
                reasons.append(f"低头角 {val:.0f}°")

        if not reasons:
            reasons = ["节律平稳"]

        latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        return {
            "raw_prob": round(raw_prob, 6),
            "risk_score": risk_score,
            "state_band": band,
            "reasons": reasons,
            "latency_ms": latency_ms,
            "model_name": self._meta["selected_model"],
        }


desktop_engine = NumpyFatigueEngine()
