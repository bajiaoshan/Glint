"""Glint V4.0 — Background OpenCV Vision Sensor & Windows Global Input-Idle Monitor.

- Captures frames continuously in a background thread even when the Glint desktop card
  is minimized and the user is watching video, reading, or coding in another app.
- Processes every frame strictly in volatile RAM; zero image/video frames are ever saved.
- Queries Windows user32.GetLastInputInfo() for OS-wide keyboard/mouse idle seconds to
  schedule micro-break nudges cleanly at natural flow pauses.
"""

from __future__ import annotations

import ctypes
import math
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def get_system_idle_seconds() -> float:
    """Return Windows OS-wide seconds elapsed since last keyboard/mouse input."""
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick_now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            elapsed_ms = (tick_now - (lii.dwTime & 0xFFFFFFFF)) & 0xFFFFFFFF
            return round(elapsed_ms / 1000.0, 1)
    except Exception:
        pass
    return 0.0


SIM_PRESETS: dict[str, dict[str, Any]] = {
    "normal": {
        "blink_rate_1m": 16.0,
        "incomplete_blink_ratio": 0.14,
        "perclos_1m": 0.055,
        "mean_blink_dur_ms": 175.0,
        "ear_ratio_to_baseline": 0.98,
        "viewing_dist_cm": 54.0,
        "continuous_screen_min": 14.0,
        "head_pitch_deg": 10.0,
        "confidence": 0.95,
        "luma": 136.0,
        "face_detected": True,
    },
    "mild": {
        "blink_rate_1m": 7.5,
        "incomplete_blink_ratio": 0.40,
        "perclos_1m": 0.19,
        "mean_blink_dur_ms": 275.0,
        "ear_ratio_to_baseline": 0.83,
        "viewing_dist_cm": 33.0,
        "continuous_screen_min": 30.0,
        "head_pitch_deg": 21.0,
        "confidence": 0.92,
        "luma": 112.0,
        "face_detected": True,
    },
    "high": {
        "blink_rate_1m": 5.0,
        "incomplete_blink_ratio": 0.56,
        "perclos_1m": 0.28,
        "mean_blink_dur_ms": 340.0,
        "ear_ratio_to_baseline": 0.74,
        "viewing_dist_cm": 28.0,
        "continuous_screen_min": 66.0,
        "head_pitch_deg": 28.0,
        "confidence": 0.91,
        "luma": 102.0,
        "face_detected": True,
    },
    "dark": {
        "blink_rate_1m": 12.0,
        "incomplete_blink_ratio": 0.20,
        "perclos_1m": 0.10,
        "mean_blink_dur_ms": 200.0,
        "ear_ratio_to_baseline": 0.92,
        "viewing_dist_cm": 48.0,
        "continuous_screen_min": 20.0,
        "head_pitch_deg": 12.0,
        "confidence": 0.42,
        "luma": 22.0,
        "face_detected": False,
    },
}


AWAY_RESET_SECONDS = 180.0
ACTIVE_TYPING_IDLE_SEC = 15.0


@dataclass
class VisionSnapshot:
    features: dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0
    luma: float = 0.0
    face_detected: bool = False
    camera_active: bool = False
    camera_status: str = "待机"
    source_mode: str = "camera"  # "camera" | "sim"
    sim_preset: str = "normal"
    idle_seconds: float = 0.0
    fps: float = 0.0
    raw_ear_proxy: float = 0.29
    away_seconds: float = 0.0
    auto_reset_seq: int = 0
    last_away_duration_s: float = 0.0


class DesktopVisionMonitor:
    """Continuous local-only OpenCV camera sensor running on a daemon thread."""

    def __init__(self, camera_index: int = 0) -> None:
        self._camera_index = camera_index
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._running = False
        self._source_mode = "camera"  # "camera" or "sim"
        self._sim_preset = "normal"
        self._session_start_ts = time.time()

        # Baseline calibration values
        self._baseline_ear_proxy = 0.29
        self._baseline_face_ratio = 0.28
        self._baseline_dist_cm = 52.0

        # Temporal feature accumulators
        self._blink_times: deque[float] = deque(maxlen=120)
        self._blink_durations_ms: deque[float] = deque(maxlen=30)
        self._incomplete_flags: deque[float] = deque(maxlen=30)
        self._closed_window: deque[int] = deque(maxlen=300)  # ~30s at 10 fps
        self._eye_energy_hist: deque[float] = deque(maxlen=50)

        self._in_blink = False
        self._blink_start_ts = 0.0
        self._last_blink_end_ts = 0.0
        self._blink_min_ratio = 1.0
        self._left_eye_hist: deque[float] = deque(maxlen=50)
        self._right_eye_hist: deque[float] = deque(maxlen=50)
        self._active_screen_sec = 0.0
        self._last_rhythm_ts = time.time()
        self._last_gaze_ts = time.time()
        self._away_reset_armed = False
        self._auto_reset_seq = 0
        self._last_away_duration_s = 0.0
        self._smooth_dist_cm = 52.0
        self._smooth_ear_ratio = 0.96
        self._smooth_pitch = 12.0

        self._snapshot = VisionSnapshot(
            features={k: float(v) for k, v in SIM_PRESETS["normal"].items() if k not in ("confidence", "luma", "face_detected")},
            confidence=0.92,
            luma=120.0,
            face_detected=False,
            camera_active=False,
            camera_status="待机",
            source_mode="camera",
        )

    def set_baseline(self, baseline_ear: float, baseline_dist_cm: float) -> None:
        with self._lock:
            if baseline_ear > 0.05:
                self._baseline_ear_proxy = float(baseline_ear)
            if 20.0 <= baseline_dist_cm <= 85.0:
                self._baseline_dist_cm = float(baseline_dist_cm)

    def set_source_mode(self, mode: str, preset: str | None = None) -> None:
        with self._lock:
            if mode in ("camera", "rhythm", "sim"):
                self._source_mode = mode
            else:
                self._source_mode = "camera"
            if preset and preset in SIM_PRESETS:
                self._sim_preset = preset

    def set_sim_preset(self, preset: str) -> None:
        if preset in SIM_PRESETS:
            with self._lock:
                self._sim_preset = preset

    def _clear_fatigue_accumulators_unlocked(self, now: float) -> None:
        """Reset continuous timer & rolling ocular fatigue buffers to fresh post-rest baseline."""
        self._session_start_ts = now
        self._active_screen_sec = 0.0
        self._blink_times.clear()
        self._blink_durations_ms.clear()
        self._incomplete_flags.clear()
        self._closed_window.clear()
        self._eye_energy_hist.clear()
        self._left_eye_hist.clear()
        self._right_eye_hist.clear()
        self._in_blink = False
        self._blink_start_ts = 0.0
        self._last_blink_end_ts = 0.0
        self._blink_min_ratio = 1.0
        self._smooth_ear_ratio = 0.98
        self._smooth_pitch = 12.0
        self._smooth_dist_cm = self._baseline_dist_cm
        self._snapshot.features = {
            "blink_rate_1m": 15.0,
            "incomplete_blink_ratio": 0.14,
            "perclos_1m": 0.055,
            "mean_blink_dur_ms": 175.0,
            "ear_ratio_to_baseline": 0.98,
            "viewing_dist_cm": round(self._baseline_dist_cm, 1),
            "continuous_screen_min": 0.0,
            "head_pitch_deg": 12.0,
        }

    def reset_continuous_timer(self) -> None:
        now = time.time()
        with self._lock:
            self._clear_fatigue_accumulators_unlocked(now)
            self._last_gaze_ts = now
            self._away_reset_armed = False

    def start(self) -> None:
        now = time.time()
        with self._lock:
            if self._running:
                return
            self._running = True
            self._session_start_ts = now
            self._last_gaze_ts = now
            self._last_rhythm_ts = now
            self._away_reset_armed = False
            self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="glint-vision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        with self._lock:
            self._snapshot.camera_active = False
            self._snapshot.camera_status = "已暂停"

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def get_snapshot(self) -> VisionSnapshot:
        idle_s = get_system_idle_seconds()
        with self._lock:
            snap = VisionSnapshot(
                features=dict(self._snapshot.features),
                confidence=self._snapshot.confidence,
                luma=self._snapshot.luma,
                face_detected=self._snapshot.face_detected,
                camera_active=self._snapshot.camera_active,
                camera_status=self._snapshot.camera_status,
                source_mode=self._source_mode,
                sim_preset=self._sim_preset,
                idle_seconds=idle_s,
                fps=self._snapshot.fps,
                raw_ear_proxy=self._snapshot.raw_ear_proxy,
                away_seconds=self._snapshot.away_seconds,
                auto_reset_seq=self._auto_reset_seq,
                last_away_duration_s=self._last_away_duration_s,
            )
        return snap

    def _open_camera(self) -> cv2.VideoCapture | None:
        for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
            cap = cv2.VideoCapture(self._camera_index, backend)
            if cap is not None and cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
                cap.set(cv2.CAP_PROP_FPS, 15)
                ok, _ = cap.read()
                if ok:
                    return cap
                cap.release()
        return None

    def _handle_no_gaze(
        self,
        now: float,
        conf: float,
        luma: float,
        status: str,
        allow_typing_bridge: bool = True,
        idle_override: float | None = None,
    ) -> None:
        """Record a non-frontal/absent frame; bridge active head-down typing & arm reset only after >= 180s idle away."""
        self._in_blink = False
        idle_s = get_system_idle_seconds() if idle_override is None else float(idle_override)

        # Multimodal active-typing bridge: user looking down at keyboard while actively typing/mousing
        # counts as continuous near-work eye-use rather than pausing or resetting fatigue accumulation.
        if allow_typing_bridge and idle_s < ACTIVE_TYPING_IDLE_SEC:
            with self._lock:
                away_s = max(0.0, now - self._last_gaze_ts)
                if self._away_reset_armed or away_s >= AWAY_RESET_SECONDS:
                    self._last_away_duration_s = round(max(self._last_away_duration_s, away_s), 1)
                    self._away_reset_armed = False
                    self._clear_fatigue_accumulators_unlocked(now)
                    self._auto_reset_seq += 1
                self._last_gaze_ts = now
                self._snapshot.away_seconds = 0.0
                elapsed_min = max(0.05, (now - self._session_start_ts) / 60.0)
                self._smooth_pitch = 0.88 * self._smooth_pitch + 0.12 * 24.0
                feats = dict(self._snapshot.features)
                feats["continuous_screen_min"] = round(elapsed_min, 1)
                feats["head_pitch_deg"] = round(self._smooth_pitch, 1)
                self._snapshot.features = feats
                self._snapshot.confidence = 0.78
                self._snapshot.luma = round(luma, 1)
                self._snapshot.face_detected = False
                self._snapshot.camera_active = True
                self._snapshot.camera_status = "低头键入 · 持续计入"
            return

        with self._lock:
            away_s = max(0.0, now - self._last_gaze_ts)
            self._snapshot.confidence = round(conf, 3)
            self._snapshot.luma = round(luma, 1)
            self._snapshot.face_detected = False
            self._snapshot.camera_active = True
            self._snapshot.away_seconds = round(away_s, 1)
            # Only treat as genuine away-break reset when both face absent AND keyboard/mouse idle >= 15s for >= 180s
            if idle_s >= ACTIVE_TYPING_IDLE_SEC and away_s >= AWAY_RESET_SECONDS:
                self._away_reset_armed = True
                self._last_away_duration_s = round(away_s, 1)
                self._clear_fatigue_accumulators_unlocked(now)
                self._snapshot.camera_status = "已离屏休息 · 回来重算"
            else:
                self._snapshot.camera_status = status

    def _on_valid_gaze_frame(self, now: float) -> bool:
        """Return True if returning from an away break >= 90s (including PC sleep/lock)."""
        with self._lock:
            away_s = max(0.0, now - self._last_gaze_ts)
            recovered = False
            if self._away_reset_armed or away_s >= AWAY_RESET_SECONDS:
                self._last_away_duration_s = round(max(self._last_away_duration_s, away_s), 1)
                self._away_reset_armed = False
                self._clear_fatigue_accumulators_unlocked(now)
                self._auto_reset_seq += 1
                recovered = True
            self._last_gaze_ts = now
            self._snapshot.away_seconds = 0.0
            return recovered

    def _extract_frame_metrics(self, frame_bgr: np.ndarray, now: float) -> None:
        h, w = frame_bgr.shape[:2]
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        luma = float(np.mean(gray))

        if luma < 32.0:
            self._handle_no_gaze(
                now,
                max(0.15, min(0.50, luma / 64.0)),
                luma,
                "暗光挂起",
                allow_typing_bridge=False,
            )
            return

        # Strict frontal skin-region candidate check (no blind background fallback!)
        ycrcb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
        mask = cv2.inRange(ycrcb, np.array([32, 133, 77], dtype=np.uint8), np.array([240, 174, 127], dtype=np.uint8))
        border_x = int(w * 0.10)
        mask[:, :border_x] = 0
        mask[:, w - border_x :] = 0
        mask = cv2.erode(mask, None, iterations=1)
        mask = cv2.dilate(mask, None, iterations=2)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        face_box = None
        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest)
            if area >= (w * h) * 0.045:
                x, y, fw, fh = cv2.boundingRect(largest)
                aspect = fw / max(1.0, float(fh))
                extent = area / max(1.0, float(fw * fh))
                cx_norm = (x + fw * 0.5) / float(w)
                if fw >= 48 and fh >= 58 and 0.52 <= aspect <= 1.32 and extent >= 0.42 and 0.20 <= cx_norm <= 0.80:
                    face_box = (x, y, fw, fh)

        if face_box is None:
            # Strict rejection: side-angled laptop or absent user -> pause cleanly instead of fake blinks
            self._handle_no_gaze(now, 0.28, luma, "未正对镜头 · 挂起")
            return

        fx, fy, fw, fh = face_box
        # Bilateral left/right eye-box symmetry verification (rejects blank wall & severe side profile)
        ey1 = max(0, int(fy + fh * 0.22))
        ey2 = min(h, int(fy + fh * 0.48))
        lx1, lx2 = max(0, int(fx + fw * 0.14)), min(w, int(fx + fw * 0.46))
        rx1, rx2 = max(0, int(fx + fw * 0.54)), min(w, int(fx + fw * 0.86))
        left_roi = gray[ey1:ey2, lx1:lx2]
        right_roi = gray[ey1:ey2, rx1:rx2]

        if left_roi.size < 40 or right_roi.size < 40:
            self._handle_no_gaze(now, 0.30, luma, "未正对镜头 · 挂起")
            return

        l_grad = float(np.mean(np.abs(cv2.Sobel(left_roi, cv2.CV_32F, 0, 1, ksize=3))))
        r_grad = float(np.mean(np.abs(cv2.Sobel(right_roi, cv2.CV_32F, 0, 1, ksize=3))))
        sym_ratio = max(l_grad, r_grad) / max(1.0, min(l_grad, r_grad))

        if min(l_grad, r_grad) < 8.0 or sym_ratio > 2.35:
            # One eye occluded (side profile) or smooth non-face surface -> strictly pause
            self._handle_no_gaze(now, 0.35, luma, "偏角过大 · 已挂起")
            return

        # Valid frontal gaze confirmed: check if returning from >= 90s natural break
        self._on_valid_gaze_frame(now)

        conf = min(0.96, 0.78 + min(0.18, (luma - 32.0) / 240.0))
        face_ratio = max(0.14, min(0.65, fw / float(w)))
        est_dist = max(24.0, min(78.0, self._baseline_dist_cm * (self._baseline_face_ratio / face_ratio)))
        self._smooth_dist_cm = 0.84 * self._smooth_dist_cm + 0.16 * est_dist

        face_cy = (fy + fh * 0.5) / float(h)
        est_pitch = max(4.0, min(35.0, 10.0 + (face_cy - 0.44) * 42.0))
        self._smooth_pitch = 0.85 * self._smooth_pitch + 0.15 * est_pitch

        self._left_eye_hist.append(l_grad)
        self._right_eye_hist.append(r_grad)
        l_base = max(9.0, float(np.percentile(self._left_eye_hist, 78))) if len(self._left_eye_hist) >= 10 else max(9.0, l_grad)
        r_base = max(9.0, float(np.percentile(self._right_eye_hist, 78))) if len(self._right_eye_hist) >= 10 else max(9.0, r_grad)
        l_ratio = l_grad / l_base
        r_ratio = r_grad / r_base
        both_ratio = 0.5 * (l_ratio + r_ratio)

        # Synchronous bilateral dip required for a genuine blink (filters unilateral noise)
        is_closed = (l_ratio < 0.76 and r_ratio < 0.76) and ((l_base - l_grad) >= 2.8 and (r_base - r_grad) >= 2.8)
        self._closed_window.append(1 if is_closed else 0)

        if is_closed and not self._in_blink:
            self._in_blink = True
            self._blink_start_ts = now
            self._blink_min_ratio = both_ratio
        elif is_closed and self._in_blink:
            self._blink_min_ratio = min(self._blink_min_ratio, both_ratio)
        elif not is_closed and self._in_blink:
            dur_ms = (now - self._blink_start_ts) * 1000.0
            self._in_blink = False
            if 85.0 <= dur_ms <= 620.0 and (now - self._last_blink_end_ts) >= 0.30:
                self._last_blink_end_ts = now
                self._blink_times.append(now)
                self._blink_durations_ms.append(dur_ms)
                self._incomplete_flags.append(1.0 if self._blink_min_ratio > 0.66 else 0.0)

        while self._blink_times and (now - self._blink_times[0]) > 60.0:
            self._blink_times.popleft()

        elapsed_min = max(0.05, (now - self._session_start_ts) / 60.0)
        obs_window_s = min(60.0, max(12.0, now - self._session_start_ts))
        raw_blink_rate = len(self._blink_times) * (60.0 / obs_window_s)
        prior_weight = max(0.0, 1.0 - (now - self._session_start_ts) / 25.0)
        blink_rate_1m = round(max(3.0, min(26.0, prior_weight * 14.5 + (1.0 - prior_weight) * raw_blink_rate)), 1)

        perclos_1m = round(float(np.mean(self._closed_window)) if self._closed_window else 0.055, 3)
        mean_dur_ms = round(float(np.mean(self._blink_durations_ms)) if self._blink_durations_ms else 180.0, 1)
        inc_ratio = round(float(np.mean(self._incomplete_flags)) if self._incomplete_flags else 0.15, 3)

        raw_ear_proxy = round(max(0.16, min(0.38, self._baseline_ear_proxy * min(1.06, max(0.66, both_ratio)))), 3)
        target_ear_ratio = max(0.68, min(1.06, raw_ear_proxy / max(0.15, self._baseline_ear_proxy)))
        self._smooth_ear_ratio = 0.85 * self._smooth_ear_ratio + 0.15 * target_ear_ratio

        features = {
            "blink_rate_1m": blink_rate_1m,
            "incomplete_blink_ratio": inc_ratio,
            "perclos_1m": perclos_1m,
            "mean_blink_dur_ms": mean_dur_ms,
            "ear_ratio_to_baseline": round(self._smooth_ear_ratio, 3),
            "viewing_dist_cm": round(self._smooth_dist_cm, 1),
            "continuous_screen_min": round(elapsed_min, 1),
            "head_pitch_deg": round(self._smooth_pitch, 1),
        }

        with self._lock:
            self._snapshot.features = features
            self._snapshot.confidence = round(conf, 3)
            self._snapshot.luma = round(luma, 1)
            self._snapshot.face_detected = True
            self._snapshot.camera_active = True
            self._snapshot.camera_status = "正脸双眼实时"
            self._snapshot.raw_ear_proxy = raw_ear_proxy

    def _emit_rhythm_frame(self, now: float) -> None:
        """No-camera flow rhythm mode driven by real Windows active keyboard/mouse duration."""
        raw_dt = max(0.0, now - self._last_rhythm_ts)
        dt = min(2.0, raw_dt)
        self._last_rhythm_ts = now
        idle_s = get_system_idle_seconds()
        with self._lock:
            if raw_dt >= AWAY_RESET_SECONDS:
                # PC sleep/lock gap >= 90s counts as natural break
                self._away_reset_armed = False
                self._last_away_duration_s = round(raw_dt, 1)
                self._active_screen_sec = 0.0
                self._session_start_ts = now
                self._auto_reset_seq += 1
                self._last_gaze_ts = now
                self._snapshot.away_seconds = 0.0
            elif idle_s >= AWAY_RESET_SECONDS:
                # Natural break >= 90s: reset accumulated screen fatigue and arm return notification
                if self._active_screen_sec > 0.0 or not self._away_reset_armed:
                    self._away_reset_armed = True
                    self._last_away_duration_s = round(idle_s, 1)
                    self._active_screen_sec = 0.0
                    self._session_start_ts = now
                self._snapshot.away_seconds = round(idle_s, 1)
            elif idle_s < 45.0:
                if self._away_reset_armed:
                    self._away_reset_armed = False
                    self._active_screen_sec = 0.0
                    self._session_start_ts = now
                    self._auto_reset_seq += 1
                self._active_screen_sec += dt
                self._last_gaze_ts = now
                self._snapshot.away_seconds = 0.0

        active_min = round(self._active_screen_sec / 60.0, 1)
        # Estimate progressive dry-eye load strictly from continuous screen focus duration
        load = min(1.0, active_min / 55.0)
        features = {
            "blink_rate_1m": round(16.0 - 9.5 * load, 1),
            "incomplete_blink_ratio": round(0.15 + 0.36 * load, 3),
            "perclos_1m": round(0.06 + 0.18 * load, 3),
            "mean_blink_dur_ms": round(175.0 + 135.0 * load, 1),
            "ear_ratio_to_baseline": round(0.98 - 0.20 * load, 3),
            "viewing_dist_cm": round(self._baseline_dist_cm, 1),
            "continuous_screen_min": active_min,
            "head_pitch_deg": 14.0,
        }
        with self._lock:
            self._snapshot.features = features
            self._snapshot.confidence = 0.90
            self._snapshot.luma = 120.0
            self._snapshot.face_detected = True
            self._snapshot.camera_active = False
            self._snapshot.camera_status = f"心流节律 · 连续 {active_min:.0f}分"
            self._snapshot.raw_ear_proxy = self._baseline_ear_proxy

    def _emit_sim_frame(self, now: float) -> None:
        with self._lock:
            preset_name = self._sim_preset
        p = SIM_PRESETS.get(preset_name, SIM_PRESETS["normal"])
        # Subtle lifelike micro-variation so metrics feel alive without jitter
        wave = math.sin(now * 0.9)
        features = {
            "blink_rate_1m": round(max(3.0, p["blink_rate_1m"] + wave * 0.4), 1),
            "incomplete_blink_ratio": round(p["incomplete_blink_ratio"], 3),
            "perclos_1m": round(p["perclos_1m"], 3),
            "mean_blink_dur_ms": round(p["mean_blink_dur_ms"] + wave * 4.0, 1),
            "ear_ratio_to_baseline": round(p["ear_ratio_to_baseline"], 3),
            "viewing_dist_cm": round(p["viewing_dist_cm"] + math.cos(now * 0.7) * 0.6, 1),
            "continuous_screen_min": round(p["continuous_screen_min"] + (now - self._session_start_ts) / 60.0, 1),
            "head_pitch_deg": round(p["head_pitch_deg"], 1),
        }
        with self._lock:
            self._snapshot.features = features
            self._snapshot.confidence = float(p["confidence"])
            self._snapshot.luma = float(p["luma"])
            self._snapshot.face_detected = bool(p["face_detected"])
            self._snapshot.camera_active = True
            self._snapshot.camera_status = f"模拟 · {preset_name}"
            self._snapshot.raw_ear_proxy = round(self._baseline_ear_proxy * p["ear_ratio_to_baseline"], 3)

    def _loop(self) -> None:
        cap: cv2.VideoCapture | None = None
        last_t = time.perf_counter()
        retry_after = 0.0

        try:
            while not self._stop_event.is_set():
                now = time.time()
                with self._lock:
                    mode = self._source_mode

                if mode == "sim":
                    if cap is not None:
                        cap.release()
                        cap = None
                    self._emit_sim_frame(now)
                    time.sleep(0.25)
                    continue

                if mode == "rhythm":
                    if cap is not None:
                        cap.release()
                        cap = None
                    self._emit_rhythm_frame(now)
                    time.sleep(0.35)
                    continue

                if cap is None and now >= retry_after:
                    cap = self._open_camera()
                    if cap is None:
                        retry_after = now + 3.0
                        with self._lock:
                            self._snapshot.camera_active = False
                            self._snapshot.camera_status = "摄像头占用·已切模拟"
                        self._emit_sim_frame(now)
                        time.sleep(0.35)
                        continue

                if cap is not None:
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        cap.release()
                        cap = None
                        retry_after = now + 2.0
                        continue
                    self._extract_frame_metrics(frame, now)
                    t_now = time.perf_counter()
                    dt = max(0.01, t_now - last_t)
                    last_t = t_now
                    with self._lock:
                        self._snapshot.fps = round(0.8 * self._snapshot.fps + 0.2 * (1.0 / dt), 1)
                    # ~10 FPS keeps CPU < 2% while capturing 100-400ms blinks reliably
                    time.sleep(0.085)
                else:
                    self._emit_sim_frame(now)
                    time.sleep(0.30)
        finally:
            if cap is not None:
                cap.release()
