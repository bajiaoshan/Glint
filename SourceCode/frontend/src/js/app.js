import { LocalVisionEngine, SIM_PRESETS } from './vision.js';

const CIRC = 2 * Math.PI * 90;
const COLOR_NAMES = {
  emerald: 'Emerald',
  glacier: 'Glacier',
  amber: 'Amber',
  violet: 'Violet',
  mono: 'Mono',
};

const htmlEl = document.documentElement;
const hiddenVideo = document.getElementById('hiddenVideo');
const calibVideo = document.getElementById('calibVideo');
const vision = new LocalVisionEngine(hiddenVideo);

const views = {
  monitor: document.getElementById('view-monitor'),
  calibration: document.getElementById('view-calibration'),
  insights: document.getElementById('view-insights'),
  settings: document.getElementById('view-settings'),
};
const tabBtns = document.querySelectorAll('.tab-item');
const allSwatches = document.querySelectorAll('.swatch');
const glowEl = document.getElementById('peripheralGlow');
const islandEl = document.getElementById('dynamicIsland');
const islandDot = document.getElementById('islandDot');
const islandText = document.getElementById('islandText');
const ringProgress = document.getElementById('ringProgress');
const restProgress = document.getElementById('restProgress');
const stateTag = document.getElementById('stateTag');
const sheetBackdrop = document.getElementById('sheetBackdrop');
const clearBackdrop = document.getElementById('clearBackdrop');
const sheetPrompt = document.getElementById('sheetPrompt');
const restPanel = document.getElementById('restPanel');

// Video companion mode elements
const videoOverlay = document.getElementById('videoOverlay');
const videoFloatPill = document.getElementById('videoFloatPill');
const videoPlayBadge = document.getElementById('videoPlayBadge');
const videoStateTag = document.getElementById('videoStateTag');
const btnVideoPlayPause = document.getElementById('btnVideoPlayPause');
const videoProgressBar = document.getElementById('videoProgressBar');
const videoTimeText = document.getElementById('videoTimeText');

let sessionId = null;
let currentMode = 'idle'; // idle | camera | sim
let currentSimKey = 'normal';
let currentScene = '阅读';
let inVideoOverlay = false;
let isVideoPlaying = true;
let videoSeconds = 504; // 08:24
let videoTickTimer = null;
let lastRisk = 0;
let lastBand = 'normal';
let lastReasons = [];
let dndUntil = 0;
let snoozeUntil = 0;
let pollTimer = null;
let restTimer = null;
let calibTimer = null;
let lastInteractionTs = Date.now();

['pointerdown', 'pointermove', 'wheel', 'keydown'].forEach((evt) => {
  window.addEventListener(evt, () => { lastInteractionTs = Date.now(); }, { passive: true });
});

function updateClock() {
  const now = new Date();
  document.getElementById('statusClock').textContent =
    `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
}
updateClock();
setInterval(updateClock, 30000);

function setRing(el, pct) {
  const clamped = Math.max(0, Math.min(100, pct));
  el.style.strokeDashoffset = String(CIRC * (1 - clamped / 100));
}

async function apiJson(url, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function applyAccent(color, persist = false) {
  if (!COLOR_NAMES[color]) return;
  htmlEl.setAttribute('data-accent', color);
  document.getElementById('themeNameTag').textContent = COLOR_NAMES[color];
  allSwatches.forEach((s) => s.classList.toggle('active', s.dataset.color === color));
  if (persist) apiJson('/api/profile', 'POST', { accent_color: color }).catch(() => {});
}

function applyTheme(theme, persist = false) {
  htmlEl.setAttribute('data-theme', theme);
  document.getElementById('btnThemeToggle').textContent = theme === 'dark' ? '浅色' : '深色';
  if (persist) apiJson('/api/profile', 'POST', { theme_mode: theme }).catch(() => {});
}

function switchTab(name) {
  closeVideoMode();
  Object.entries(views).forEach(([k, el]) => el.classList.toggle('active', k === name));
  tabBtns.forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
  document.getElementById('appContent').scrollTop = 0;
  if (name === 'insights') refreshInsights();
}

function openVideoMode(playing = true) {
  inVideoOverlay = true;
  videoOverlay.classList.add('active');
  setVideoPlaying(playing);
  document.getElementById('dockViewMonitor').classList.remove('active');
  document.getElementById('dockViewVideo').classList.add('active');
  currentScene = '视频';
  document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((b) => b.classList.toggle('active', b.dataset.scene === '视频'));
  if (currentMode === 'idle') {
    startSimMode('mild', false);
  } else {
    syncVideoInterventionUI();
  }
}

function closeVideoMode() {
  inVideoOverlay = false;
  videoOverlay.classList.remove('active');
  videoFloatPill.classList.remove('show');
  if (videoTickTimer) {
    clearInterval(videoTickTimer);
    videoTickTimer = null;
  }
  document.getElementById('dockViewMonitor').classList.add('active');
  document.getElementById('dockViewVideo').classList.remove('active');
}

function setVideoPlaying(playing) {
  isVideoPlaying = playing;
  btnVideoPlayPause.textContent = playing ? '❚❚' : '▶';
  videoPlayBadge.textContent = playing ? 'PLAYING · 1080P' : 'PAUSED · 空窗期';
  if (videoTickTimer) clearInterval(videoTickTimer);
  if (playing) {
    closeSheet();
    videoTickTimer = setInterval(() => {
      videoSeconds = (videoSeconds + 1) % 1200;
      const m = String(Math.floor(videoSeconds / 60)).padStart(2, '0');
      const s = String(videoSeconds % 60).padStart(2, '0');
      videoTimeText.textContent = `${m}:${s}`;
      videoProgressBar.style.width = `${Math.round((videoSeconds / 1200) * 100)}%`;
    }, 1000);
  }
  syncVideoInterventionUI();
}

function syncVideoInterventionUI() {
  if (!inVideoOverlay) return;
  const muted = Date.now() < snoozeUntil || Date.now() < dndUntil;
  if (lastBand === 'high' && !muted) {
    videoStateTag.className = 'state-tag warn';
    videoStateTag.textContent = isVideoPlaying ? '护眼灯 · 播放保护' : '暂停空窗';
    if (isVideoPlaying) {
      // Never pop full/half sheet while watching: show non-blocking 52pt mini pill only
      closeSheet();
      document.getElementById('floatPillText').textContent = lastReasons.slice(0, 2).join(' · ') || '眼疲劳偏高';
      videoFloatPill.classList.add('show');
    } else {
      // Video paused = natural opportune breakpoint -> gently slide up compact Bottom Sheet
      videoFloatPill.classList.remove('show');
      openBreakSheet(lastRisk, lastReasons);
    }
  } else if (lastBand === 'mild' || (lastBand === 'high' && muted)) {
    videoFloatPill.classList.remove('show');
    videoStateTag.className = 'state-tag';
    videoStateTag.textContent = muted ? '已暂缓提醒' : '边缘护眼灯';
  } else if (lastBand === 'paused') {
    videoFloatPill.classList.remove('show');
    videoStateTag.className = 'state-tag paused';
    videoStateTag.textContent = '弱光挂起';
  } else {
    videoFloatPill.classList.remove('show');
    videoStateTag.className = 'state-tag';
    videoStateTag.textContent = '视频护眼';
  }
}

function closeSheet() {
  sheetBackdrop.classList.remove('open');
  if (restTimer) {
    clearInterval(restTimer);
    restTimer = null;
  }
  sheetPrompt.style.display = 'block';
  restPanel.classList.remove('active');
}

function openBreakSheet(risk, reasons) {
  document.getElementById('sheetRiskTag').textContent = `风险 ${Math.round(risk)}`;
  const box = document.getElementById('sheetReasons');
  box.innerHTML = '';
  (reasons.length ? reasons : ['建议放松 20 秒']).forEach((r) => {
    const span = document.createElement('span');
    span.className = 'reason-line-tag';
    span.textContent = r;
    box.appendChild(span);
  });
  sheetPrompt.style.display = 'block';
  restPanel.classList.remove('active');
  sheetBackdrop.classList.add('open');
}

function startGuidedRest() {
  videoFloatPill.classList.remove('show');
  sheetBackdrop.classList.add('open');
  sheetPrompt.style.display = 'none';
  restPanel.classList.add('active');
  let sec = 20;
  const numEl = document.getElementById('restNum');
  const cueEl = document.getElementById('restCue');
  numEl.textContent = '20';
  cueEl.textContent = '远眺 6 米外';
  setRing(restProgress, 100);
  if (restTimer) clearInterval(restTimer);
  restTimer = setInterval(async () => {
    sec -= 1;
    if (sec <= 0) {
      clearInterval(restTimer);
      restTimer = null;
      closeSheet();
      await sendFeedback('rest_done');
      return;
    }
    numEl.textContent = String(sec);
    setRing(restProgress, (sec / 20) * 100);
    cueEl.textContent = sec <= 10 ? '缓慢完整眨眼 3 次' : '远眺 6 米外';
  }, 1000);
}

function renderPrediction(pred, features, confidence, sourceLabel, autoSheet = true) {
  glowEl.className = 'peripheral-glow';
  islandDot.className = 'island-dot';
  islandEl.classList.remove('expanded');
  ringProgress.setAttribute('class', 'ring-progress');
  stateTag.className = 'state-tag';

  document.getElementById('dockModel').textContent = pred.model_name;
  document.getElementById('dockLatency').textContent = `${pred.latency_ms} ms`;
  document.getElementById('dockSource').textContent = sourceLabel;
  document.getElementById('dockConf').textContent = `${Math.round(confidence * 100)}%`;
  const biasText = `${pred.bias_offset >= 0 ? '+' : ''}${pred.bias_offset.toFixed(1)}`;
  document.getElementById('biasDisplay').textContent = biasText;
  document.getElementById('detBias').textContent = biasText;

  lastBand = pred.state_band;

  if (pred.state_band === 'paused' || pred.risk_score === null) {
    islandDot.classList.add('paused');
    islandEl.classList.add('expanded');
    islandText.textContent = '弱光暂停';
    ringProgress.classList.add('paused');
    stateTag.classList.add('paused');
    stateTag.textContent = '弱光挂起';
    document.getElementById('valRisk').textContent = '--';
    document.getElementById('ringUnit').textContent = '光线偏弱 · 自动暂停';
    document.getElementById('valBlink').textContent = '--';
    document.getElementById('valDist').textContent = '--';
    document.getElementById('detEar').textContent = '--';
    document.getElementById('detPerclos').textContent = '--';
    document.getElementById('detIncomp').textContent = '--';
    setRing(ringProgress, 0);
    syncVideoInterventionUI();
    return;
  }

  lastRisk = pred.risk_score;
  lastReasons = pred.reasons || [];
  document.getElementById('valRisk').textContent = String(Math.round(pred.risk_score));
  document.getElementById('valBlink').textContent = String(Math.round(features.blink_rate_1m));
  document.getElementById('valDist').textContent = String(Math.round(features.viewing_dist_cm));
  document.getElementById('valDur').textContent = String(Math.round(features.continuous_screen_min));
  document.getElementById('detEar').textContent = `${features.ear_ratio_to_baseline.toFixed(2)}x`;
  document.getElementById('detPerclos').textContent = `${Math.round(features.perclos_1m * 100)}%`;
  document.getElementById('detIncomp').textContent = `${Math.round(features.incomplete_blink_ratio * 100)}%`;
  setRing(ringProgress, pred.risk_score);

  if (pred.state_band === 'normal') {
    islandText.textContent = 'Glint · 运行中';
    stateTag.textContent = '专注正常';
    document.getElementById('ringUnit').textContent = pred.reasons[0] || '低风险 · 本地监测';
  } else if (pred.state_band === 'mild') {
    glowEl.classList.add('state-mild');
    islandEl.classList.add('expanded');
    islandText.textContent = '边缘护眼灯 · 轻眨眼';
    stateTag.textContent = '边缘微光';
    document.getElementById('ringUnit').textContent = pred.reasons.slice(0, 2).join(' · ');
  } else if (pred.state_band === 'high') {
    glowEl.classList.add('state-high');
    islandDot.classList.add('warn');
    islandEl.classList.add('expanded');
    islandText.textContent = inVideoOverlay && isVideoPlaying ? '播放中 · 柔光提示' : '微休息 · 20s';
    ringProgress.classList.add('warn');
    stateTag.classList.add('warn');
    stateTag.textContent = '建议微休';
    document.getElementById('ringUnit').textContent = pred.reasons.slice(0, 2).join(' · ');

    if (!inVideoOverlay) {
      const now = Date.now();
      const inFlowWindow = now - lastInteractionTs >= 2500;
      if (autoSheet && now > dndUntil && now > snoozeUntil && inFlowWindow && !sheetBackdrop.classList.contains('open')) {
        openBreakSheet(pred.risk_score, pred.reasons);
      }
    }
  }
  syncVideoInterventionUI();
}

async function runPredictTick(persist = true, autoSheet = true) {
  let snapshot;
  let sourceLabel;
  if (currentMode === 'camera') {
    snapshot = vision.getFeatureSnapshot();
    sourceLabel = '前置摄像头';
  } else if (currentMode === 'sim') {
    const preset = SIM_PRESETS[currentSimKey] || SIM_PRESETS.normal;
    snapshot = { confidence: preset.confidence, features: { ...preset.features } };
    sourceLabel = preset.label;
  } else {
    return;
  }

  try {
    const pred = await apiJson('/api/predict', 'POST', {
      session_id: sessionId,
      scene_mode: currentScene,
      confidence: snapshot.confidence,
      features: snapshot.features,
      persist,
    });
    renderPrediction(pred, snapshot.features, snapshot.confidence, sourceLabel, autoSheet);
  } catch (err) {
    console.error(err);
  }
}

async function startCameraMonitoring() {
  stopMonitoring();
  try {
    await vision.startCamera(calibVideo);
    currentMode = 'camera';
    const sess = await apiJson('/api/session/start', 'POST', { scene_mode: currentScene, camera_mode: 'webcam' });
    sessionId = sess.session_id;
    document.getElementById('btnStartLive').textContent = '暂停监测';
    setActiveSignalDock('dockCamBtn');
    await runPredictTick(true, false);
    pollTimer = setInterval(() => runPredictTick(true, true), 3000);
  } catch {
    await startSimMode('normal', false);
  }
}

async function startSimMode(presetKey, forceOpenHigh = false) {
  stopMonitoring();
  currentMode = 'sim';
  currentSimKey = presetKey;
  const sess = await apiJson('/api/session/start', 'POST', { scene_mode: currentScene, camera_mode: `sim_${presetKey}` });
  sessionId = sess.session_id;
  document.getElementById('btnStartLive').textContent = '暂停监测';
  const dockMap = { normal: 'dockSimNormal', mild: 'dockSimMild', high: 'dockSimHigh', dark: 'dockSimDark' };
  setActiveSignalDock(dockMap[presetKey] || 'dockSimNormal');
  await runPredictTick(true, false);
  if (forceOpenHigh && presetKey === 'high' && !inVideoOverlay) {
    openBreakSheet(lastRisk, lastReasons);
  }
  pollTimer = setInterval(() => runPredictTick(false, false), 5000);
}

function stopMonitoring() {
  vision.stop(calibVideo);
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  currentMode = 'idle';
  document.getElementById('btnStartLive').textContent = '开启端侧视觉监测';
  glowEl.className = 'peripheral-glow';
  islandDot.className = 'island-dot paused';
  islandEl.classList.remove('expanded');
  islandText.textContent = 'Glint · 待机';
  stateTag.className = 'state-tag paused';
  stateTag.textContent = '已暂停';
}

function setActiveSignalDock(id) {
  ['dockCamBtn', 'dockSimNormal', 'dockSimMild', 'dockSimHigh', 'dockSimDark'].forEach((k) => {
    const el = document.getElementById(k);
    if (el) el.classList.toggle('active', k === id);
  });
}

async function sendFeedback(type) {
  try {
    const res = await apiJson('/api/feedback', 'POST', {
      session_id: sessionId,
      feedback_type: type,
      risk_at_feedback: lastRisk,
      reasons: lastReasons,
    });
    const biasText = `${res.bias_after >= 0 ? '+' : ''}${res.bias_after.toFixed(1)}`;
    document.getElementById('biasDisplay').textContent = biasText;
    document.getElementById('detBias').textContent = biasText;
    videoFloatPill.classList.remove('show');
    if (type === 'snooze') {
      snoozeUntil = Date.now() + 5 * 60 * 1000;
      islandText.textContent = '已延后 5 分钟';
    } else if (type === 'not_tired') {
      snoozeUntil = Date.now() + 3 * 60 * 1000;
      islandText.textContent = '阈值已微调';
      await runPredictTick(false, false);
    } else if (type === 'eye_dry') {
      snoozeUntil = 0;
      islandText.textContent = '阈值已调严';
      await runPredictTick(false, false);
    } else if (type === 'rest_done') {
      islandText.textContent = '微休息已完成';
      if (currentMode === 'sim') currentSimKey = 'normal';
      await runPredictTick(false, false);
    }
  } catch (err) {
    console.error(err);
  }
}

async function refreshInsights() {
  try {
    const [ins, model] = await Promise.all([apiJson('/api/insights'), apiJson('/api/model/summary')]);
    document.getElementById('insightSummary').textContent = `微休息 ${ins.micro_breaks_done} 次`;
    document.getElementById('avgBlinkNum').textContent = ins.avg_blink_rate ? `均值 ${ins.avg_blink_rate}` : '暂无采样';
    document.getElementById('modelNameTag').textContent =
      `${model.selected_model} · AUC ${model.test_metrics[model.selected_model].roc_auc.toFixed(2)}`;

    const stemBox = document.getElementById('stemChart');
    stemBox.innerHTML = '';
    const buckets = ins.buckets.length ? ins.buckets : [{ label: '待采样', blink_rate: 15, risk_score: 20 }];
    buckets.forEach((b) => {
      const col = document.createElement('div');
      col.className = 'stem-col';
      const stick = document.createElement('div');
      stick.className = `stem-stick${b.blink_rate < 10 ? ' warn' : ''}`;
      stick.style.height = `${Math.max(16, Math.min(95, (b.blink_rate / 20) * 90))}%`;
      const lbl = document.createElement('span');
      lbl.className = 'stem-label';
      lbl.textContent = b.label;
      col.appendChild(stick);
      col.appendChild(lbl);
      stemBox.appendChild(col);
    });

    const wList = document.getElementById('weightList');
    wList.innerHTML = '';
    model.permutation_importance.slice(0, 4).forEach((item) => {
      const pct = Math.round(item.normalized_weight * 100);
      const row = document.createElement('div');
      row.className = 'weight-row';
      row.innerHTML = `
        <div class="weight-top"><span>${item.label_zh}</span><strong>${pct}%</strong></div>
        <div class="weight-track"><div class="weight-bar" style="width:${Math.max(8, Math.min(100, pct * 2.2))}%;"></div></div>
      `;
      wList.appendChild(row);
    });
  } catch (err) {
    console.error(err);
  }
}

// Event bindings
tabBtns.forEach((b) => b.addEventListener('click', () => { closeSheet(); switchTab(b.dataset.tab); }));
allSwatches.forEach((s) => s.addEventListener('click', () => applyAccent(s.dataset.color, true)));

document.getElementById('btnToggleDetail').addEventListener('click', () => {
  const drawer = document.getElementById('detailDrawer');
  const open = drawer.classList.toggle('open');
  document.getElementById('detailArrow').textContent = open ? '−' : '+';
});

document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((btn) => {
  btn.addEventListener('click', async () => {
    document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    currentScene = btn.dataset.scene;
    await apiJson('/api/profile', 'POST', { scene_mode: currentScene }).catch(() => {});
    if (currentMode !== 'idle') await runPredictTick(false, false);
  });
});

document.getElementById('btnStartLive').addEventListener('click', () => {
  if (currentMode === 'idle') startCameraMonitoring();
  else stopMonitoring();
});

document.getElementById('dynamicIsland').addEventListener('click', () => {
  if (inVideoOverlay) {
    setVideoPlaying(!isVideoPlaying);
    return;
  }
  switchTab('monitor');
  if (currentMode === 'idle') startCameraMonitoring();
  else stopMonitoring();
});

document.getElementById('btnOpenVideoMode').addEventListener('click', () => openVideoMode(true));
document.getElementById('btnCloseVideoMode').addEventListener('click', () => closeVideoMode());
document.getElementById('btnVideoOrient').addEventListener('click', (e) => {
  const isLand = videoOverlay.classList.toggle('landscape');
  e.target.textContent = isLand ? '竖屏' : '横屏';
});
document.getElementById('btnVideoPlayPause').addEventListener('click', () => setVideoPlaying(!isVideoPlaying));
document.getElementById('btnFloatRest').addEventListener('click', () => { setVideoPlaying(false); startGuidedRest(); });
document.getElementById('btnFloatNotTired').addEventListener('click', () => sendFeedback('not_tired'));

document.getElementById('btnManualBreak').addEventListener('click', () => {
  openBreakSheet(lastRisk || 72, lastReasons.length ? lastReasons : ['主动微休息']);
});

document.getElementById('btnStartRest').addEventListener('click', startGuidedRest);
document.getElementById('btnSnooze').addEventListener('click', async () => { closeSheet(); await sendFeedback('snooze'); });
document.getElementById('btnNotTired').addEventListener('click', async () => { closeSheet(); await sendFeedback('not_tired'); });
document.getElementById('btnCloseRest').addEventListener('click', () => closeSheet());

// Dock controls
document.getElementById('dockViewMonitor').addEventListener('click', () => closeVideoMode());
document.getElementById('dockViewVideo').addEventListener('click', () => openVideoMode(true));
document.getElementById('dockCamBtn').addEventListener('click', () => startCameraMonitoring());
document.getElementById('dockSimNormal').addEventListener('click', () => startSimMode('normal', false));
document.getElementById('dockSimMild').addEventListener('click', () => startSimMode('mild', false));
document.getElementById('dockSimHigh').addEventListener('click', () => startSimMode('high', !inVideoOverlay));
document.getElementById('dockSimDark').addEventListener('click', () => startSimMode('dark', false));

// Calibration
document.getElementById('btnRunCalib').addEventListener('click', async () => {
  const ring = document.getElementById('calibRing');
  const pctEl = document.getElementById('calibPct');
  const stEl = document.getElementById('calibStatus');
  try {
    if (currentMode !== 'camera') await vision.startCamera(calibVideo);
  } catch {
    // Allow baseline completion even without webcam
  }
  let p = 0;
  if (calibTimer) clearInterval(calibTimer);
  calibTimer = setInterval(async () => {
    p += 10;
    setRing(ring, p);
    pctEl.textContent = `${p}%`;
    stEl.textContent = p < 100 ? '采集中 · 自然眨眼' : '基线已保存';
    if (p >= 100) {
      clearInterval(calibTimer);
      calibTimer = null;
      const base = vision.captureCalibrationBaseline();
      document.getElementById('baseEar').textContent = String(base.baseline_ear);
      document.getElementById('baseDist').textContent = `${base.baseline_dist_cm} cm`;
      await apiJson('/api/profile', 'POST', { ...base, calibrated: 1 }).catch(() => {});
      setTimeout(() => {
        switchTab('monitor');
        if (vision.running) {
          currentMode = 'camera';
          runPredictTick(true, false);
        } else {
          startSimMode('normal', false);
        }
      }, 350);
    }
  }, 220);
});

document.getElementById('btnFallbackMode').addEventListener('click', () => {
  switchTab('monitor');
  startSimMode('normal', false);
});

// Settings & iOS Destructive Clear Sheet (R1-P5)
document.getElementById('btnThemeToggle').addEventListener('click', () => {
  const next = htmlEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  applyTheme(next, true);
});

document.getElementById('btnTightenBias').addEventListener('click', () => sendFeedback('eye_dry'));

document.getElementById('btnDnd').addEventListener('click', (e) => {
  if (Date.now() < dndUntil) {
    dndUntil = 0;
    e.target.textContent = '关闭';
    islandText.textContent = 'Glint · 运行中';
  } else {
    dndUntil = Date.now() + 30 * 60 * 1000;
    e.target.textContent = '已开启 30m';
    islandText.textContent = '免打扰 30m';
  }
});

document.getElementById('btnOpenClearSheet').addEventListener('click', () => {
  clearBackdrop.classList.add('open');
});
document.getElementById('btnCancelClear').addEventListener('click', () => {
  clearBackdrop.classList.remove('open');
});
document.getElementById('btnConfirmClear').addEventListener('click', async () => {
  await apiJson('/api/data/clear', 'POST', {});
  clearBackdrop.classList.remove('open');
  document.getElementById('biasDisplay').textContent = '0.0';
  document.getElementById('detBias').textContent = '0.0';
});

// Bootstrap
async function bootstrap() {
  try {
    const [profile, model, lan] = await Promise.all([
      apiJson('/api/profile'),
      apiJson('/api/model/summary'),
      apiJson('/api/lan-info').catch(() => ({ iphone_https_url: 'https://127.0.0.1:8443' })),
    ]);
    document.getElementById('dockLanUrl').textContent = lan.iphone_https_url;
    applyAccent(profile.accent_color || 'emerald', false);
    applyTheme(profile.theme_mode || 'dark', false);
    currentScene = profile.scene_mode || '阅读';
    document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((b) => b.classList.toggle('active', b.dataset.scene === currentScene));
    document.getElementById('baseEar').textContent = String(profile.baseline_ear);
    document.getElementById('baseDist').textContent = `${profile.baseline_dist_cm} cm`;
    const biasText = `${profile.bias_offset >= 0 ? '+' : ''}${Number(profile.bias_offset).toFixed(1)}`;
    document.getElementById('biasDisplay').textContent = biasText;
    document.getElementById('detBias').textContent = biasText;
    document.getElementById('dockModel').textContent = model.selected_model;

    const params = new URLSearchParams(window.location.search);
    const sim = params.get('sim');
    const tab = params.get('tab');
    const theme = params.get('theme');
    const accent = params.get('accent');
    const videoParam = params.get('video'); // playing | paused
    if (accent) applyAccent(accent, false);
    if (theme === 'light' || theme === 'dark') applyTheme(theme, false);
    if (videoParam) {
      openVideoMode(videoParam !== 'paused');
    }
    if (sim && SIM_PRESETS[sim]) {
      await startSimMode(sim, params.get('sheet') === '1');
    }
    if (params.get('detail') === '1') {
      document.getElementById('detailDrawer').classList.add('open');
      document.getElementById('detailArrow').textContent = '−';
    }
    if (params.get('clear_sheet') === '1') {
      switchTab('settings');
      clearBackdrop.classList.add('open');
    } else if (tab && views[tab] && !videoParam) {
      switchTab(tab);
    }
  } catch (err) {
    console.error('Bootstrap failed:', err);
  }
}

bootstrap();
