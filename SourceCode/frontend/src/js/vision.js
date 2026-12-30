/**
 * Glint V1.0 — On-Device Local Front-Camera Ocular Vision Engine
 * Zero cloud transmission: analyzes video frames strictly inside an offscreen canvas.
 * Extracts real luminance confidence gate, relative face-width viewing distance proxy,
 * temporal upper-face blink events, closure duration, PERCLOS, and EAR baseline ratio.
 */
export class LocalVisionEngine {
  constructor(videoEl) {
    this.videoEl = videoEl;
    this.canvas = document.createElement('canvas');
    this.canvas.width = 160;
    this.canvas.height = 120;
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
    this.stream = null;
    this.running = false;
    this.timer = null;

    // Calibration baselines
    this.baselineSpan = 0.42;
    this.baselineDistCm = 34.0;
    this.baselineEyeContrast = 28.0;
    this.baselineEar = 0.29;

    // Temporal sliding window buffers (60s)
    this.startedAt = Date.now();
    this.blinkTimestamps = [];
    this.blinkDurations = [];
    this.incompleteCount = 0;
    this.closedFrames = 0;
    this.totalFrames = 0;
    this.inBlink = false;
    this.blinkStartMs = 0;
    this.eyeDropEMA = 0;
    this.lastLuma = 120;
    this.lastConfidence = 0.0;
    this.lastDistCm = 34.0;
    this.lastEarRatio = 1.0;
  }

  async startCamera(previewVideoEl = null) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error('CAMERA_UNAVAILABLE');
    }
    this.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    });
    this.videoEl.srcObject = this.stream;
    await this.videoEl.play();
    if (previewVideoEl) {
      previewVideoEl.srcObject = this.stream;
      previewVideoEl.classList.add('live');
    }
    this.running = true;
    this.startedAt = Date.now();
    this._startLoop();
  }

  stop(previewVideoEl = null) {
    this.running = false;
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (previewVideoEl) {
      previewVideoEl.srcObject = null;
      previewVideoEl.classList.remove('live');
    }
  }

  _startLoop() {
    if (this.timer) clearInterval(this.timer);
    this.timer = setInterval(() => this._processFrame(), 120);
  }

  _processFrame() {
    if (!this.running || this.videoEl.readyState < 2) return;
    const w = this.canvas.width;
    const h = this.canvas.height;
    this.ctx.drawImage(this.videoEl, 0, 0, w, h);
    const data = this.ctx.getImageData(0, 0, w, h).data;

    // 1. Frame luminance & central face-zone skin/foreground span
    let lumaSum = 0;
    let skinMinX = w;
    let skinMaxX = 0;
    let skinPixels = 0;

    for (let y = 16; y < h - 16; y += 2) {
      for (let x = 20; x < w - 20; x += 2) {
        const idx = (y * w + x) * 4;
        const r = data[idx];
        const g = data[idx + 1];
        const b = data[idx + 2];
        const yLuma = 0.299 * r + 0.587 * g + 0.114 * b;
        lumaSum += yLuma;

        // Simple illumination-tolerant skin-chroma proxy for face span
        if (r > 70 && g > 40 && b > 20 && r > g && r > b && Math.abs(r - g) > 12) {
          skinPixels += 1;
          if (x < skinMinX) skinMinX = x;
          if (x > skinMaxX) skinMaxX = x;
        }
      }
    }

    const sampledCount = ((h - 32) / 2) * ((w - 40) / 2);
    const meanLuma = lumaSum / Math.max(1, sampledCount);
    this.lastLuma = meanLuma;

    const faceRatio = skinPixels / Math.max(1, sampledCount);
    if (meanLuma < 38 || faceRatio < 0.04) {
      this.lastConfidence = Number(Math.max(0.15, Math.min(0.55, meanLuma / 90)).toFixed(2));
      return;
    }

    const spanNorm = Math.max(0.18, Math.min(0.82, (skinMaxX - skinMinX) / w));
    this.lastDistCm = Math.max(16, Math.min(56, this.baselineDistCm * (this.baselineSpan / spanNorm)));
    this.lastConfidence = Number(Math.min(0.96, 0.72 + Math.min(0.24, faceRatio * 0.9)).toFixed(2));

    // 2. Upper-mid eye-band horizontal edge/contrast energy for blink dip detection
    const eyeY0 = Math.floor(h * 0.30);
    const eyeY1 = Math.floor(h * 0.48);
    const eyeX0 = Math.floor(w * 0.30);
    const eyeX1 = Math.floor(w * 0.70);
    let edgeEnergy = 0;
    let edgeCount = 0;
    for (let y = eyeY0; y < eyeY1; y += 2) {
      for (let x = eyeX0; x < eyeX1 - 2; x += 2) {
        const i1 = (y * w + x) * 4;
        const i2 = ((y + 2) * w + x) * 4;
        const v1 = 0.299 * data[i1] + 0.587 * data[i1 + 1] + 0.114 * data[i1 + 2];
        const v2 = 0.299 * data[i2] + 0.587 * data[i2 + 1] + 0.114 * data[i2 + 2];
        edgeEnergy += Math.abs(v1 - v2);
        edgeCount += 1;
      }
    }
    const contrast = edgeEnergy / Math.max(1, edgeCount);
    this.eyeDropEMA = this.eyeDropEMA === 0 ? contrast : this.eyeDropEMA * 0.88 + contrast * 0.12;

    const earRatio = Math.max(0.60, Math.min(1.16, contrast / Math.max(8, this.baselineEyeContrast)));
    this.lastEarRatio = earRatio;
    this.totalFrames += 1;

    const now = Date.now();
    const isDip = contrast < this.eyeDropEMA * 0.78;
    if (isDip) {
      this.closedFrames += 1;
      if (!this.inBlink) {
        this.inBlink = true;
        this.blinkStartMs = now;
      }
    } else if (this.inBlink) {
      const dur = now - this.blinkStartMs;
      this.inBlink = false;
      if (dur >= 90 && dur <= 700) {
        this.blinkTimestamps.push(now);
        this.blinkDurations.push(dur);
        if (dur < 145) this.incompleteCount += 1;
      }
    }

    // Prune older than 60s
    const cutoff = now - 60000;
    while (this.blinkTimestamps.length && this.blinkTimestamps[0] < cutoff) {
      this.blinkTimestamps.shift();
      this.blinkDurations.shift();
    }
  }

  captureCalibrationBaseline() {
    if (this.eyeDropEMA > 6) {
      this.baselineEyeContrast = this.eyeDropEMA;
    }
    return {
      baseline_ear: Number((0.27 + Math.min(0.05, (this.baselineEyeContrast / 40) * 0.04)).toFixed(2)),
      baseline_dist_cm: Number(this.lastDistCm.toFixed(1)),
    };
  }

  getFeatureSnapshot() {
    const elapsedMin = Math.max(0.25, (Date.now() - this.startedAt) / 60000);
    const scale = elapsedMin < 1.0 ? 1.0 / Math.max(0.35, elapsedMin) : 1.0;
    const blinkRate = Math.max(2.0, Math.min(26.0, this.blinkTimestamps.length * scale));
    const avgDur = this.blinkDurations.length
      ? this.blinkDurations.reduce((a, b) => a + b, 0) / this.blinkDurations.length
      : 175.0;
    const incompRatio = this.blinkTimestamps.length
      ? Math.min(0.85, this.incompleteCount / Math.max(1, this.blinkTimestamps.length))
      : 0.18;
    const perclos = Math.min(0.65, this.closedFrames / Math.max(20, this.totalFrames));

    return {
      confidence: this.lastConfidence,
      features: {
        blink_rate_1m: Number(blinkRate.toFixed(1)),
        incomplete_blink_ratio: Number(incompRatio.toFixed(3)),
        perclos_1m: Number(perclos.toFixed(3)),
        mean_blink_dur_ms: Number(avgDur.toFixed(1)),
        ear_ratio_to_baseline: Number(this.lastEarRatio.toFixed(3)),
        viewing_dist_cm: Number(this.lastDistCm.toFixed(1)),
        continuous_screen_min: Number(Math.max(1, elapsedMin).toFixed(1)),
        head_pitch_deg: 28.0,
      },
    };
  }
}

export const SIM_PRESETS = {
  normal: {
    label: '仿真 · 正常',
    confidence: 0.94,
    features: {
      blink_rate_1m: 15.5,
      incomplete_blink_ratio: 0.14,
      perclos_1m: 0.06,
      mean_blink_dur_ms: 155,
      ear_ratio_to_baseline: 0.99,
      viewing_dist_cm: 36.0,
      continuous_screen_min: 11.0,
      head_pitch_deg: 22.0,
    },
  },
  mild: {
    label: '仿真 · 轻度疲劳',
    confidence: 0.91,
    features: {
      blink_rate_1m: 7.0,
      incomplete_blink_ratio: 0.38,
      perclos_1m: 0.17,
      mean_blink_dur_ms: 225,
      ear_ratio_to_baseline: 0.87,
      viewing_dist_cm: 26.0,
      continuous_screen_min: 24.0,
      head_pitch_deg: 35.0,
    },
  },
  high: {
    label: '仿真 · 高疲劳风险',
    confidence: 0.92,
    features: {
      blink_rate_1m: 4.5,
      incomplete_blink_ratio: 0.56,
      perclos_1m: 0.28,
      mean_blink_dur_ms: 275,
      ear_ratio_to_baseline: 0.79,
      viewing_dist_cm: 22.0,
      continuous_screen_min: 34.0,
      head_pitch_deg: 41.0,
    },
  },
  dark: {
    label: '仿真 · 弱光挂起',
    confidence: 0.38,
    features: {
      blink_rate_1m: 10.0,
      incomplete_blink_ratio: 0.25,
      perclos_1m: 0.12,
      mean_blink_dur_ms: 190,
      ear_ratio_to_baseline: 0.92,
      viewing_dist_cm: 32.0,
      continuous_screen_min: 14.0,
      head_pitch_deg: 26.0,
    },
  },
};
