"""Glint V7.6.3 — Serene Natural Auditory Cue for 60-Second Far-Gaze Rest Completion.

Synthesizes a soft, warm two-tone harmonic chime (reminiscent of a felt-mallet
wooden marimba / gentle singing bowl in the 250-600 Hz warm register) so users
can genuinely keep their eyes off the screen looking 6m away and return only
upon hearing the calm completion chime.
"""

from __future__ import annotations

import wave
import winsound
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "SourceCode" / "desktop" / "assets"
ASSET_DIR.mkdir(parents=True, exist_ok=True)
CHIME_WAV = ASSET_DIR / "rest_chime.wav"

CHIME_VERSION = 2
CHIME_SAMPLE_RATE = 44100
CHIME_DURATION_SEC = 1.45
CHIME_EXPECTED_FRAMES = int(CHIME_SAMPLE_RATE * CHIME_DURATION_SEC)


def _is_current_wav(wav_path: Path) -> bool:
    """Return True only if wav_path exists and matches the current chime spec."""
    if not wav_path.exists() or wav_path.stat().st_size <= 4000:
        return False
    try:
        with wave.open(str(wav_path), "rb") as wf:
            return (
                wf.getnchannels() == 1
                and wf.getsampwidth() == 2
                and wf.getframerate() == CHIME_SAMPLE_RATE
                and wf.getnframes() == CHIME_EXPECTED_FRAMES
            )
    except Exception:
        return False


def ensure_chime_wav(wav_path: Path = CHIME_WAV, force: bool = False) -> Path:
    """Synthesize a calm 1.45s 44.1kHz mono WAV chime if missing or outdated."""
    if not force and _is_current_wav(wav_path):
        return wav_path

    sr = CHIME_SAMPLE_RATE
    dur = CHIME_DURATION_SEC
    n = CHIME_EXPECTED_FRAMES
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float64)

    def soft_tone(t_arr: np.ndarray, t0: float, freq: float, decay: float, amp: float) -> np.ndarray:
        dt = np.maximum(0.0, t_arr - t0)
        active = (t_arr >= t0).astype(np.float64)
        # Smooth 55ms cosine fade-in mimics a soft felt mallet strike
        attack = np.clip(dt / 0.055, 0.0, 1.0)
        attack = 0.5 - 0.5 * np.cos(np.pi * attack)
        env = active * attack * np.exp(-dt / decay)
        # Warm fundamental + subtle, fast-decaying 2nd harmonic (no 3rd harmonic)
        sig = (
            1.00 * np.sin(2.0 * np.pi * freq * dt)
            + 0.08 * np.sin(2.0 * np.pi * (freq * 2.0) * dt) * np.exp(-dt / (decay * 0.35))
        )
        return amp * env * sig

    # Warm rising fifth in mid-low register (C4 261.63Hz -> G4 392.00Hz)
    audio = soft_tone(t, 0.00, 261.63, 0.62, 0.19) + soft_tone(t, 0.22, 392.00, 0.70, 0.17)

    # Gentle zero-phase Hann low-pass smoothing to remove any high-frequency edge
    kernel = np.hanning(17)
    kernel /= np.sum(kernel)
    audio = np.convolve(audio, kernel, mode="same")

    # Smooth 120ms cosine tail fade-out
    tail_u = np.clip((dur - t) / 0.12, 0.0, 1.0)
    tail = 0.5 - 0.5 * np.cos(np.pi * tail_u)
    audio = audio * tail

    # Remove DC offset and cap peak softly within 0.18-0.22 range
    audio = audio - np.mean(audio)
    peak = float(np.max(np.abs(audio)))
    if peak > 0.20:
        audio = audio * (0.20 / peak)
    audio = np.clip(audio, -0.95, 0.95)

    pcm16 = np.round(audio * 32767.0).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    return wav_path


def play_rest_complete_chime() -> bool:
    """Play the gentle completion chime asynchronously (never blocks UI thread)."""
    try:
        path = ensure_chime_wav()
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    p = ensure_chime_wav(force=True)
    print(f"CHIME_READY (v{CHIME_VERSION}): {p} ({p.stat().st_size} bytes)")
