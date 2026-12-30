"""Glint V1.0 — Frozen Lightweight AI Fatigue Risk Inference & Local Explainability."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "SourceCode" / "ml" / "models"
MODEL_PATH = MODEL_DIR / "glint_fatigue_model.joblib"
META_PATH = MODEL_DIR / "model_metadata.json"

SCENE_DELTAS = {
    "阅读": 0.0,
    "视频": -4.0,
    "夜间": +6.0,
}


class FatigueInferenceEngine:
    def __init__(self) -> None:
        self._model = None
        self._meta: dict[str, Any] = {}

    def load(self) -> None:
        if self._model is None:
            if not MODEL_PATH.exists() or not META_PATH.exists():
                raise FileNotFoundError("Frozen ML model not found. Run SourceCode/ml/train_and_audit.py first.")
            self._model = joblib.load(MODEL_PATH)
            self._meta = json.loads(META_PATH.read_text(encoding="utf-8"))

    @property
    def metadata(self) -> dict[str, Any]:
        self.load()
        return self._meta

    def predict(
        self,
        features: dict[str, float],
        bias_offset: float = 0.0,
        scene_mode: str = "阅读",
        confidence: float = 1.0,
    ) -> dict[str, Any]:
        self.load()
        t0 = time.perf_counter()

        # Low-confidence / low-light gating prevents false alarms
        if confidence < 0.65:
            latency_ms = round((time.perf_counter() - t0) * 1000, 3)
            return {
                "raw_prob": None,
                "risk_score": None,
                "state_band": "paused",
                "reasons": ["光线偏弱或面部未对准，已自动静默挂起"],
                "latency_ms": latency_ms,
                "model_name": self._meta["selected_model"],
            }

        feat_names = self._meta["features"]
        row = pd.DataFrame([{k: float(features[k]) for k in feat_names}])
        raw_prob = float(self._model.predict_proba(row)[0, 1])

        scene_delta = SCENE_DELTAS.get(scene_mode, 0.0)
        adjusted = max(0.0, min(100.0, raw_prob * 100.0 + float(bias_offset) + scene_delta))
        risk_score = round(adjusted, 1)
        display_score = round(risk_score)

        mild_th = float(self._meta["risk_bands"]["mild_threshold"])
        high_th = float(self._meta["risk_bands"]["high_threshold"])
        if display_score >= high_th:
            band = "high"
        elif display_score >= mild_th:
            band = "mild"
        else:
            band = "normal"

        # Compute transparent local per-prediction feature contributions
        stats = self._meta["train_feature_stats"]
        weights = {item["feature"]: item["normalized_weight"] for item in self._meta["permutation_importance"]}
        contribs = []
        for k in feat_names:
            val = float(features[k])
            z = (val - stats[k]["mean"]) / stats[k]["std"]
            risk_push = z * stats[k]["direction"] * (0.25 + weights.get(k, 0.05))
            contribs.append((risk_push, k, val))
        contribs.sort(key=lambda x: x[0], reverse=True)

        reasons = []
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
                reasons.append(f"闭眼占比 {val*100:.0f}%")
            elif k == "incomplete_blink_ratio":
                reasons.append(f"不完全眨眼 {val*100:.0f}%")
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
            "raw_prob": round(raw_prob, 4),
            "risk_score": risk_score,
            "state_band": band,
            "reasons": reasons,
            "latency_ms": latency_ms,
            "model_name": self._meta["selected_model"],
        }


engine = FatigueInferenceEngine()
