/**
 * Glint V3.0 Standalone On-Device ML Inference & Local Storage Engine
 * Runs 100% locally in iOS Safari / Mobile Browser with exact parity to scikit-learn LogisticRegression.
 * Zero server required, zero cloud upload, works fully offline after initial load.
 */
import { MODEL_WEIGHTS } from './model_weights.js';

const STORAGE_KEY = 'glint_v30_local_store';
const SCENE_DELTAS = { '阅读': 0.0, '视频': -4.0, '夜间': 6.0 };

function defaultStore() {
  return {
    profile: {
      baseline_ear: 0.29,
      baseline_dist_cm: 34.0,
      baseline_blink_rate: 15.0,
      bias_offset: 0.0,
      scene_mode: '阅读',
      accent_color: 'emerald',
      theme_mode: 'dark',
      calibrated: 0,
    },
    minute_features: [],
    interventions: [],
    user_feedback: [],
  };
}

function loadStore() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return defaultStore();
    const parsed = JSON.parse(raw);
    return {
      ...defaultStore(),
      ...parsed,
      profile: { ...defaultStore().profile, ...(parsed.profile || {}) },
    };
  } catch {
    return defaultStore();
  }
}

function saveStore(store) {
  try {
    // Cap history at 500 recent samples to keep localStorage tiny and fast
    if (store.minute_features.length > 500) {
      store.minute_features = store.minute_features.slice(-500);
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore private-mode storage quota errors gracefully
  }
}

export const LocalBackend = {
  getModelSummary() {
    return {
      selected_model: MODEL_WEIGHTS.selected_model,
      permutation_importance: MODEL_WEIGHTS.permutation_importance,
      test_metrics: {
        [MODEL_WEIGHTS.selected_model]: { roc_auc: MODEL_WEIGHTS.test_roc_auc },
      },
    };
  },

  getProfile() {
    return loadStore().profile;
  },

  updateProfile(patch) {
    const store = loadStore();
    store.profile = { ...store.profile, ...patch };
    saveStore(store);
    return store.profile;
  },

  predict({ features, confidence = 1.0, scene_mode = null, persist = true }) {
    const t0 = performance.now();
    const store = loadStore();
    const profile = store.profile;
    const activeScene = scene_mode || profile.scene_mode || '阅读';

    if (confidence < 0.65) {
      return {
        raw_prob: null,
        risk_score: null,
        state_band: 'paused',
        reasons: ['光线偏弱或面部未对准，已自动静默挂起'],
        latency_ms: Number((performance.now() - t0).toFixed(3)),
        model_name: MODEL_WEIGHTS.selected_model,
        bias_offset: Number(profile.bias_offset),
        scene_mode: activeScene,
      };
    }

    // Exact StandardScaler + LogisticRegression sigmoid computation
    const feats = MODEL_WEIGHTS.features;
    let logit = MODEL_WEIGHTS.intercept;
    for (let i = 0; i < feats.length; i += 1) {
      const val = Number(features[feats[i]]);
      const z = (val - MODEL_WEIGHTS.scaler_mean[i]) / MODEL_WEIGHTS.scaler_scale[i];
      logit += z * MODEL_WEIGHTS.coef[i];
    }
    const rawProb = 1.0 / (1.0 + Math.exp(-logit));

    const sceneDelta = SCENE_DELTAS[activeScene] ?? 0.0;
    const adjusted = Math.max(0.0, Math.min(100.0, rawProb * 100.0 + Number(profile.bias_offset) + sceneDelta));
    const riskScore = Number(adjusted.toFixed(1));
    const displayScore = Math.round(riskScore);

    let band = 'normal';
    if (displayScore >= MODEL_WEIGHTS.risk_bands.high_threshold) band = 'high';
    else if (displayScore >= MODEL_WEIGHTS.risk_bands.mild_threshold) band = 'mild';

    // Local per-prediction feature attribution
    const stats = MODEL_WEIGHTS.train_feature_stats;
    const wMap = Object.fromEntries(MODEL_WEIGHTS.permutation_importance.map((it) => [it.feature, it.normalized_weight]));
    const contribs = feats.map((k) => {
      const val = Number(features[k]);
      const z = (val - stats[k].mean) / stats[k].std;
      return { push: z * stats[k].direction * (0.25 + (wMap[k] || 0.05)), k, val };
    });
    contribs.sort((a, b) => b.push - a.push);

    const reasons = [];
    for (const item of contribs.slice(0, 3)) {
      if (item.push <= 0.05) continue;
      if (item.k === 'blink_rate_1m') reasons.push(`眨眼 ${Math.round(item.val)}/分`);
      else if (item.k === 'viewing_dist_cm') reasons.push(`视距 ${Math.round(item.val)}cm`);
      else if (item.k === 'continuous_screen_min') reasons.push(`连续 ${Math.round(item.val)}分`);
      else if (item.k === 'perclos_1m') reasons.push(`闭眼占比 ${Math.round(item.val * 100)}%`);
      else if (item.k === 'incomplete_blink_ratio') reasons.push(`不完全眨眼 ${Math.round(item.val * 100)}%`);
      else if (item.k === 'ear_ratio_to_baseline') reasons.push(`眼裂收窄 ${item.val.toFixed(2)}x`);
      else if (item.k === 'mean_blink_dur_ms') reasons.push(`闭眼时长 ${Math.round(item.val)}ms`);
      else if (item.k === 'head_pitch_deg') reasons.push(`低头角 ${Math.round(item.val)}°`);
    }
    if (!reasons.length) reasons.push('节律平稳');

    if (persist) {
      store.minute_features.push({
        ts: new Date().toISOString().slice(0, 19),
        blink_rate_1m: Number(features.blink_rate_1m),
        viewing_dist_cm: Number(features.viewing_dist_cm),
        perclos_1m: Number(features.perclos_1m),
        risk_score: riskScore,
        state_band: band,
        confidence: Number(confidence),
      });
      saveStore(store);
    }

    return {
      raw_prob: Number(rawProb.toFixed(6)),
      risk_score: riskScore,
      state_band: band,
      reasons,
      latency_ms: Number((performance.now() - t0).toFixed(3)),
      model_name: MODEL_WEIGHTS.selected_model,
      bias_offset: Number(profile.bias_offset),
      scene_mode: activeScene,
    };
  },

  feedback({ feedback_type, risk_at_feedback = 0, reasons = [] }) {
    const store = loadStore();
    const biasBefore = Number(store.profile.bias_offset);
    const deltaMap = { not_tired: -4.5, eye_dry: 4.5, snooze: -1.0, rest_done: 0.0 };
    const delta = deltaMap[feedback_type] ?? 0.0;
    const biasAfter = Number(Math.max(-18.0, Math.min(18.0, biasBefore + delta)).toFixed(2));
    const ts = new Date().toISOString().slice(0, 19);

    store.interventions.push({ ts, trigger_risk: risk_at_feedback, reasons, action_taken: feedback_type });
    if (['not_tired', 'eye_dry', 'snooze'].includes(feedback_type)) {
      store.user_feedback.push({ ts, feedback_type, risk_at_feedback, bias_before: biasBefore, bias_after: biasAfter });
      store.profile.bias_offset = biasAfter;
    }
    saveStore(store);
    return { feedback_type, bias_before: biasBefore, bias_after: biasAfter, delta: Number((biasAfter - biasBefore).toFixed(2)) };
  },

  getInsights() {
    const store = loadStore();
    const recent = store.minute_features.slice(-48);
    const restDone = store.interventions.filter((i) => i.action_taken === 'rest_done').length;
    const avgBlink = recent.length
      ? Number((recent.reduce((a, r) => a + r.blink_rate_1m, 0) / recent.length).toFixed(1))
      : 0.0;

    const buckets = [];
    if (recent.length) {
      const step = Math.max(1, Math.floor(recent.length / 6));
      for (let i = 0; i < recent.length; i += step) {
        const chunk = recent.slice(i, i + step);
        const label = chunk[chunk.length - 1].ts.slice(11, 16);
        const bAvg = Number((chunk.reduce((a, c) => a + c.blink_rate_1m, 0) / chunk.length).toFixed(1));
        buckets.push({ label, blink_rate: bAvg });
      }
    }
    return {
      sample_count: store.minute_features.length,
      micro_breaks_done: restDone,
      avg_blink_rate: avgBlink,
      buckets: buckets.slice(-6),
    };
  },

  exportCsvText() {
    const store = loadStore();
    const header = 'ts,blink_rate_1m,viewing_dist_cm,perclos_1m,risk_score,state_band,confidence';
    const lines = store.minute_features.map(
      (r) => `${r.ts},${r.blink_rate_1m},${r.viewing_dist_cm},${r.perclos_1m},${r.risk_score},${r.state_band},${r.confidence}`
    );
    return [header, ...lines].join('\n');
  },

  clearAll() {
    const fresh = defaultStore();
    saveStore(fresh);
    return { cleared: true, profile: fresh.profile };
  },
};
