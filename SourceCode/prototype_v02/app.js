// Glint V0.2.1 — Minimalist Hairline iOS Controller
(function () {
  const htmlEl = document.documentElement;
  const CIRC = 2 * Math.PI * 90; // 565.48
  const views = {
    monitor: document.getElementById('view-monitor'),
    calibration: document.getElementById('view-calibration'),
    insights: document.getElementById('view-insights'),
    settings: document.getElementById('view-settings'),
  };
  const tabBtns = document.querySelectorAll('.tab-item');
  const consoleBtns = document.querySelectorAll('.console-btn');
  const allSwatches = document.querySelectorAll('.swatch');

  const glowEl = document.getElementById('peripheralGlow');
  const islandEl = document.getElementById('dynamicIsland');
  const islandDot = document.getElementById('islandDot');
  const islandText = document.getElementById('islandText');
  const ringProgress = document.getElementById('ringProgress');
  const stateTag = document.getElementById('stateTag');
  const sheetBackdrop = document.getElementById('sheetBackdrop');
  const sheetPrompt = document.getElementById('sheetPrompt');
  const restPanel = document.getElementById('restPanel');

  const COLOR_NAMES = {
    emerald: 'Emerald',
    glacier: 'Glacier',
    amber: 'Amber',
    violet: 'Violet',
    mono: 'Mono',
  };

  let isPaused = false;
  let isDnd = false;
  let restTimer = null;
  let calibTimer = null;

  function setRing(el, pct) {
    const clamped = Math.max(0, Math.min(100, pct));
    el.style.strokeDashoffset = String(CIRC * (1 - clamped / 100));
  }

  function setAccent(color) {
    if (!COLOR_NAMES[color]) return;
    htmlEl.setAttribute('data-accent', color);
    document.getElementById('themeNameTag').textContent = COLOR_NAMES[color];
    allSwatches.forEach((s) => s.classList.toggle('active', s.dataset.color === color));
  }

  function setTheme(theme) {
    htmlEl.setAttribute('data-theme', theme);
    document.getElementById('btnThemeToggle').textContent = theme === 'dark' ? '浅色' : '深色';
  }

  function switchTab(name) {
    Object.entries(views).forEach(([k, el]) => el.classList.toggle('active', k === name));
    tabBtns.forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
    document.getElementById('appContent').scrollTop = 0;
  }

  function setActiveConsole(key) {
    consoleBtns.forEach((b) => b.classList.toggle('active', b.dataset.jump === key));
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

  function setMonitorState(mode) {
    closeSheet();
    glowEl.className = 'peripheral-glow';
    islandDot.className = 'island-dot';
    islandEl.classList.remove('expanded');
    ringProgress.setAttribute('class', 'ring-progress');
    stateTag.className = 'state-tag';

    const valRisk = document.getElementById('valRisk');
    const ringUnit = document.getElementById('ringUnit');
    const valBlink = document.getElementById('valBlink');
    const valDist = document.getElementById('valDist');
    const valDur = document.getElementById('valDur');
    const btnToggle = document.getElementById('btnToggleMonitor');

    if (mode === 'normal') {
      isPaused = false;
      islandText.textContent = 'Glint · 运行中';
      stateTag.textContent = '专注正常';
      valRisk.textContent = '24';
      ringUnit.textContent = '低风险 · 本地监测';
      valBlink.textContent = '15';
      valDist.textContent = '35';
      valDur.textContent = '14';
      setRing(ringProgress, 24);
      btnToggle.textContent = '暂停监测';
    } else if (mode === 'mild') {
      isPaused = false;
      glowEl.classList.add('state-mild');
      islandEl.classList.add('expanded');
      islandText.textContent = '眨眼偏慢 · 轻眨眼';
      stateTag.textContent = '边缘微光';
      valRisk.textContent = '56';
      ringUnit.textContent = '中度疲劳 · 周边提醒';
      valBlink.textContent = '7';
      valDist.textContent = '27';
      valDur.textContent = '21';
      setRing(ringProgress, 56);
      btnToggle.textContent = '暂停监测';
    } else if (mode === 'sheet' || mode === 'rest') {
      isPaused = false;
      glowEl.classList.add('state-high');
      islandDot.classList.add('warn');
      islandEl.classList.add('expanded');
      islandText.textContent = '微休息 · 20s';
      ringProgress.classList.add('warn');
      stateTag.classList.add('warn');
      stateTag.textContent = '建议微休';
      valRisk.textContent = '78';
      ringUnit.textContent = '高风险 · 空窗触发';
      valBlink.textContent = '5';
      valDist.textContent = '23';
      valDur.textContent = '26';
      setRing(ringProgress, 78);
      sheetBackdrop.classList.add('open');
      if (mode === 'rest') startGuidedRest();
    } else if (mode === 'paused') {
      isPaused = true;
      islandDot.classList.add('paused');
      islandEl.classList.add('expanded');
      islandText.textContent = '弱光暂停';
      ringProgress.classList.add('paused');
      stateTag.classList.add('paused');
      stateTag.textContent = '已暂停';
      valRisk.textContent = '--';
      ringUnit.textContent = '光线偏弱 · 自动挂起';
      valBlink.textContent = '--';
      valDist.textContent = '--';
      valDur.textContent = '14';
      setRing(ringProgress, 0);
      btnToggle.textContent = '恢复监测';
    }
  }

  function startGuidedRest() {
    sheetPrompt.style.display = 'none';
    restPanel.classList.add('active');
    let sec = 20;
    const numEl = document.getElementById('restNum');
    const cueEl = document.getElementById('restCue');
    numEl.textContent = '20';
    cueEl.textContent = '远眺 6 米外';
    if (restTimer) clearInterval(restTimer);
    restTimer = setInterval(() => {
      sec -= 1;
      if (sec <= 0) {
        clearInterval(restTimer);
        restTimer = null;
        closeSheet();
        setMonitorState('normal');
        setActiveConsole('monitor-normal');
        return;
      }
      numEl.textContent = String(sec);
      cueEl.textContent = sec <= 10 ? '缓慢完整眨眼 3 次' : '远眺 6 米外';
    }, 1000);
  }

  // Events
  tabBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      closeSheet();
      const target = btn.dataset.tab;
      switchTab(target);
      setActiveConsole(target === 'monitor' ? 'monitor-normal' : target);
    });
  });

  consoleBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const jump = btn.dataset.jump;
      setActiveConsole(jump);
      if (jump.startsWith('monitor-')) {
        switchTab('monitor');
        setMonitorState(jump.replace('monitor-', ''));
      } else {
        closeSheet();
        switchTab(jump);
      }
    });
  });

  allSwatches.forEach((sw) => {
    sw.addEventListener('click', () => setAccent(sw.dataset.color));
  });

  document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#sceneTabs .scene-line-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
    });
  });

  document.getElementById('btnToggleMonitor').addEventListener('click', () => {
    setMonitorState(isPaused ? 'normal' : 'paused');
    setActiveConsole(isPaused ? 'monitor-paused' : 'monitor-normal');
  });

  document.getElementById('dynamicIsland').addEventListener('click', () => {
    switchTab('monitor');
    setMonitorState(isPaused ? 'normal' : 'paused');
  });

  document.getElementById('btnTriggerGlow').addEventListener('click', () => {
    setMonitorState('mild');
    setActiveConsole('monitor-mild');
  });

  document.getElementById('btnTriggerBreak').addEventListener('click', () => {
    setMonitorState('sheet');
    setActiveConsole('monitor-sheet');
  });

  document.getElementById('btnStartRest').addEventListener('click', () => {
    startGuidedRest();
    setActiveConsole('monitor-rest');
  });

  document.getElementById('btnSnooze').addEventListener('click', () => {
    closeSheet();
    setMonitorState('normal');
    islandText.textContent = '已延后 5 分钟';
    setActiveConsole('monitor-normal');
  });

  document.getElementById('btnNotTired').addEventListener('click', () => {
    closeSheet();
    setMonitorState('normal');
    islandText.textContent = '阈值已微调';
    setActiveConsole('monitor-normal');
  });

  document.getElementById('btnCloseRest').addEventListener('click', () => {
    closeSheet();
    setMonitorState('normal');
    setActiveConsole('monitor-normal');
  });

  // Calibration animation
  document.getElementById('btnStartCalib').addEventListener('click', () => {
    const ring = document.getElementById('calibRing');
    const pctEl = document.getElementById('calibPct');
    const stEl = document.getElementById('calibStatus');
    let p = 0;
    if (calibTimer) clearInterval(calibTimer);
    calibTimer = setInterval(() => {
      p += 10;
      setRing(ring, p);
      pctEl.textContent = `${p}%`;
      stEl.textContent = p < 100 ? '采集中 · 自然眨眼' : '基线已锁定';
      if (p >= 100) {
        clearInterval(calibTimer);
        calibTimer = null;
        setTimeout(() => {
          switchTab('monitor');
          setMonitorState('normal');
          setActiveConsole('monitor-normal');
        }, 450);
      }
    }, 220);
  });

  document.getElementById('btnNoCam').addEventListener('click', () => {
    switchTab('monitor');
    setMonitorState('normal');
    document.getElementById('ringUnit').textContent = '无相机节律模式';
    setActiveConsole('monitor-normal');
  });

  // Settings
  document.getElementById('btnThemeToggle').addEventListener('click', () => {
    const next = htmlEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    setTheme(next);
  });

  document.getElementById('btnDnd').addEventListener('click', (e) => {
    isDnd = !isDnd;
    e.target.textContent = isDnd ? '已开启 30m' : '关闭';
  });

  document.getElementById('btnGoCalib').addEventListener('click', () => {
    switchTab('calibration');
    setActiveConsole('calibration');
  });

  document.getElementById('btnClearData').addEventListener('click', (e) => {
    e.target.textContent = e.target.textContent === '清空' ? '确认清空' : '已清空';
  });

  // URL presets for automated capture
  const params = new URLSearchParams(window.location.search);
  const preset = params.get('state');
  const theme = params.get('theme');
  const accent = params.get('accent');
  if (accent) setAccent(accent);
  if (theme === 'light' || theme === 'dark') setTheme(theme);
  if (preset) {
    if (preset.startsWith('monitor-')) {
      switchTab('monitor');
      setMonitorState(preset.replace('monitor-', ''));
    } else if (views[preset]) {
      switchTab(preset);
    }
    setActiveConsole(preset);
  }
})();
