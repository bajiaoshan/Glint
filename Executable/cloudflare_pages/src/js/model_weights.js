// Auto-exported from SourceCode/ml/models/glint_fatigue_model.joblib
// Exact numerical parity with Python scikit-learn LogisticRegression pipeline.
export const MODEL_WEIGHTS = {
  "selected_model": "LogisticRegression",
  "features": [
    "blink_rate_1m",
    "incomplete_blink_ratio",
    "perclos_1m",
    "mean_blink_dur_ms",
    "ear_ratio_to_baseline",
    "viewing_dist_cm",
    "continuous_screen_min",
    "head_pitch_deg"
  ],
  "feature_labels_zh": {
    "blink_rate_1m": "近 1 分钟眨眼频率",
    "incomplete_blink_ratio": "不完全眨眼占比",
    "perclos_1m": "眼睑闭合占比 (PERCLOS)",
    "mean_blink_dur_ms": "平均单次闭眼时长",
    "ear_ratio_to_baseline": "EAR 相对个人基线比",
    "viewing_dist_cm": "估计屏幕视距 (cm)",
    "continuous_screen_min": "连续无休盯屏时长",
    "head_pitch_deg": "低头俯仰角度"
  },
  "scaler_mean": [
    8.747416666666666,
    0.4837667559523809,
    0.2308170833333333,
    209.66964285714286,
    0.8722236011904761,
    27.649124999999998,
    27.88335714285714,
    28.523991071428572
  ],
  "scaler_scale": [
    5.034187395315235,
    0.1988080812083902,
    0.11013607622182968,
    58.97859146387717,
    0.11205665369105124,
    7.128608401804644,
    15.456654815154215,
    9.69421651927268
  ],
  "coef": [
    -0.6086640581462973,
    0.16120861728869357,
    0.1461603602833787,
    0.03568638024732889,
    -0.09120651539241767,
    -0.4223024807232364,
    0.4103797883541047,
    0.035555249461154244
  ],
  "intercept": 0.05775848646783413,
  "train_feature_stats": {
    "blink_rate_1m": {
      "mean": 8.7474,
      "std": 5.0349,
      "direction": -1
    },
    "incomplete_blink_ratio": {
      "mean": 0.4838,
      "std": 0.1988,
      "direction": 1
    },
    "perclos_1m": {
      "mean": 0.2308,
      "std": 0.1102,
      "direction": 1
    },
    "mean_blink_dur_ms": {
      "mean": 209.6696,
      "std": 58.9874,
      "direction": 1
    },
    "ear_ratio_to_baseline": {
      "mean": 0.8722,
      "std": 0.1121,
      "direction": -1
    },
    "viewing_dist_cm": {
      "mean": 27.6491,
      "std": 7.1297,
      "direction": -1
    },
    "continuous_screen_min": {
      "mean": 27.8834,
      "std": 15.459,
      "direction": 1
    },
    "head_pitch_deg": {
      "mean": 28.524,
      "std": 9.6957,
      "direction": 1
    }
  },
  "permutation_importance": [
    {
      "feature": "blink_rate_1m",
      "label_zh": "近 1 分钟眨眼频率",
      "mean_auc_drop": 0.06711,
      "std_auc_drop": 0.00542,
      "normalized_weight": 0.4079
    },
    {
      "feature": "continuous_screen_min",
      "label_zh": "连续无休盯屏时长",
      "mean_auc_drop": 0.05379,
      "std_auc_drop": 0.00738,
      "normalized_weight": 0.3269
    },
    {
      "feature": "viewing_dist_cm",
      "label_zh": "估计屏幕视距 (cm)",
      "mean_auc_drop": 0.02719,
      "std_auc_drop": 0.00768,
      "normalized_weight": 0.1653
    },
    {
      "feature": "perclos_1m",
      "label_zh": "眼睑闭合占比 (PERCLOS)",
      "mean_auc_drop": 0.0087,
      "std_auc_drop": 0.00209,
      "normalized_weight": 0.0529
    },
    {
      "feature": "incomplete_blink_ratio",
      "label_zh": "不完全眨眼占比",
      "mean_auc_drop": 0.00374,
      "std_auc_drop": 0.00303,
      "normalized_weight": 0.0227
    },
    {
      "feature": "ear_ratio_to_baseline",
      "label_zh": "EAR 相对个人基线比",
      "mean_auc_drop": 0.00267,
      "std_auc_drop": 0.00181,
      "normalized_weight": 0.0162
    },
    {
      "feature": "mean_blink_dur_ms",
      "label_zh": "平均单次闭眼时长",
      "mean_auc_drop": 0.00129,
      "std_auc_drop": 0.00066,
      "normalized_weight": 0.0079
    },
    {
      "feature": "head_pitch_deg",
      "label_zh": "低头俯仰角度",
      "mean_auc_drop": 6e-05,
      "std_auc_drop": 0.00059,
      "normalized_weight": 0.0004
    }
  ],
  "test_roc_auc": 0.7669,
  "risk_bands": {
    "mild_threshold": 45,
    "high_threshold": 70
  }
};
