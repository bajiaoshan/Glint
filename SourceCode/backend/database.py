"""Glint V1.0 — Local SQLite Persistence Layer (Zero Cloud Transmission)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DB_DIR = ROOT / "SourceCode" / "backend" / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_DB_PATH = DB_DIR / "glint_local.sqlite3"


def get_conn(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS calibration_profiles (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                baseline_ear REAL NOT NULL DEFAULT 0.29,
                baseline_dist_cm REAL NOT NULL DEFAULT 34.0,
                baseline_blink_rate REAL NOT NULL DEFAULT 15.0,
                bias_offset REAL NOT NULL DEFAULT 0.0,
                scene_mode TEXT NOT NULL DEFAULT '阅读',
                accent_color TEXT NOT NULL DEFAULT 'emerald',
                theme_mode TEXT NOT NULL DEFAULT 'dark',
                calibrated INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                scene_mode TEXT NOT NULL,
                camera_mode TEXT NOT NULL,
                micro_breaks_done INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS minute_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                ts TEXT NOT NULL,
                blink_rate_1m REAL NOT NULL,
                incomplete_blink_ratio REAL NOT NULL,
                perclos_1m REAL NOT NULL,
                mean_blink_dur_ms REAL NOT NULL,
                ear_ratio_to_baseline REAL NOT NULL,
                viewing_dist_cm REAL NOT NULL,
                continuous_screen_min REAL NOT NULL,
                head_pitch_deg REAL NOT NULL,
                risk_score REAL NOT NULL,
                state_band TEXT NOT NULL,
                confidence REAL NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS interventions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                ts TEXT NOT NULL,
                trigger_risk REAL NOT NULL,
                trigger_reasons_json TEXT NOT NULL,
                action_taken TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS user_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                risk_at_feedback REAL NOT NULL,
                bias_before REAL NOT NULL,
                bias_after REAL NOT NULL
            );
            """
        )
        now = datetime.now().isoformat(timespec="seconds")
        conn.execute(
            """
            INSERT OR IGNORE INTO calibration_profiles
            (id, baseline_ear, baseline_dist_cm, baseline_blink_rate, bias_offset, scene_mode, accent_color, theme_mode, calibrated, updated_at)
            VALUES (1, 0.29, 34.0, 15.0, 0.0, '阅读', 'emerald', 'dark', 0, ?)
            """,
            (now,),
        )
        # V5.2/V5.3/V7.5 schema migrations: edge-light color, saved palette, language & frosted glass theme
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(calibration_profiles)").fetchall()}
        if "light_color" not in cols:
            conn.execute("ALTER TABLE calibration_profiles ADD COLUMN light_color TEXT NOT NULL DEFAULT '#a78bfa'")
        if "custom_light_colors" not in cols:
            conn.execute("ALTER TABLE calibration_profiles ADD COLUMN custom_light_colors TEXT NOT NULL DEFAULT '[]'")
        if "language" not in cols:
            conn.execute("ALTER TABLE calibration_profiles ADD COLUMN language TEXT NOT NULL DEFAULT 'zh'")
        if "glass_theme" not in cols:
            conn.execute("ALTER TABLE calibration_profiles ADD COLUMN glass_theme TEXT NOT NULL DEFAULT 'violet'")
            # Sync default halo color to match the new default Twilight Purple glass theme
            conn.execute(
                "UPDATE calibration_profiles SET light_color = '#a78bfa' WHERE id = 1 AND lower(light_color) = '#34d399'"
            )


def get_profile(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    init_db(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM calibration_profiles WHERE id = 1").fetchone()
        return dict(row)


def update_profile(payload: dict[str, Any], db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    init_db(db_path)
    allowed = {
        "baseline_ear",
        "baseline_dist_cm",
        "baseline_blink_rate",
        "bias_offset",
        "scene_mode",
        "accent_color",
        "light_color",
        "custom_light_colors",
        "language",
        "glass_theme",
        "theme_mode",
        "calibrated",
    }
    updates = {k: v for k, v in payload.items() if k in allowed}
    if not updates:
        return get_profile(db_path)
    updates["updated_at"] = datetime.now().isoformat(timespec="seconds")
    cols = ", ".join(f"{k} = ?" for k in updates.keys())
    vals = list(updates.values())
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE calibration_profiles SET {cols} WHERE id = 1", vals)
    return get_profile(db_path)


def create_session(scene_mode: str, camera_mode: str, db_path: Path = DEFAULT_DB_PATH) -> int:
    init_db(db_path)
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO sessions (started_at, scene_mode, camera_mode) VALUES (?, ?, ?)",
            (now, scene_mode, camera_mode),
        )
        return int(cur.lastrowid)


def record_feature(
    session_id: int | None,
    features: dict[str, float],
    risk_score: float,
    state_band: str,
    confidence: float,
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    init_db(db_path)
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO minute_features (
                session_id, ts, blink_rate_1m, incomplete_blink_ratio, perclos_1m,
                mean_blink_dur_ms, ear_ratio_to_baseline, viewing_dist_cm,
                continuous_screen_min, head_pitch_deg, risk_score, state_band, confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                now,
                float(features["blink_rate_1m"]),
                float(features["incomplete_blink_ratio"]),
                float(features["perclos_1m"]),
                float(features["mean_blink_dur_ms"]),
                float(features["ear_ratio_to_baseline"]),
                float(features["viewing_dist_cm"]),
                float(features["continuous_screen_min"]),
                float(features["head_pitch_deg"]),
                float(risk_score),
                state_band,
                float(confidence),
            ),
        )
        return int(cur.lastrowid)


def record_feedback_and_calibrate(
    session_id: int | None,
    feedback_type: str,
    risk_at_feedback: float,
    reasons: list[str],
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Human-in-the-loop smooth threshold calibration persisted in SQLite."""
    profile = get_profile(db_path)
    bias_before = float(profile["bias_offset"])

    # Smooth bounded bias adjustment: not_tired lowers sensitivity, eye_dry raises sensitivity
    delta_map = {
        "not_tired": -4.5,
        "eye_dry": +4.5,
        "snooze": -1.0,
        "rest_done": 0.0,
    }
    delta = delta_map.get(feedback_type, 0.0)
    bias_after = round(max(-18.0, min(18.0, bias_before + delta)), 2)

    now = datetime.now().isoformat(timespec="seconds")
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO interventions (session_id, ts, trigger_risk, trigger_reasons_json, action_taken) VALUES (?, ?, ?, ?, ?)",
            (session_id, now, float(risk_at_feedback), json.dumps(reasons, ensure_ascii=False), feedback_type),
        )
        if feedback_type in ("not_tired", "eye_dry", "snooze"):
            conn.execute(
                "INSERT INTO user_feedback (ts, feedback_type, risk_at_feedback, bias_before, bias_after) VALUES (?, ?, ?, ?, ?)",
                (now, feedback_type, float(risk_at_feedback), bias_before, bias_after),
            )
            conn.execute(
                "UPDATE calibration_profiles SET bias_offset = ?, updated_at = ? WHERE id = 1",
                (bias_after, now),
            )
        if feedback_type == "rest_done" and session_id is not None:
            conn.execute(
                "UPDATE sessions SET micro_breaks_done = micro_breaks_done + 1 WHERE id = ?",
                (session_id,),
            )

    return {
        "feedback_type": feedback_type,
        "bias_before": bias_before,
        "bias_after": bias_after,
        "delta": round(bias_after - bias_before, 2),
    }


def get_insights(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    init_db(db_path)
    with get_conn(db_path) as conn:
        recent = conn.execute(
            "SELECT ts, blink_rate_1m, viewing_dist_cm, risk_score, state_band FROM minute_features ORDER BY id DESC LIMIT 48"
        ).fetchall()
        rest_count = conn.execute(
            "SELECT COUNT(*) AS c FROM interventions WHERE action_taken = 'rest_done'"
        ).fetchone()["c"]
        fb_count = conn.execute("SELECT COUNT(*) AS c FROM user_feedback").fetchone()["c"]
        sample_count = conn.execute("SELECT COUNT(*) AS c FROM minute_features").fetchone()["c"]

    recent_list = [dict(r) for r in reversed(recent)]
    if recent_list:
        avg_blink = round(sum(r["blink_rate_1m"] for r in recent_list) / len(recent_list), 1)
        avg_dist = round(sum(r["viewing_dist_cm"] for r in recent_list) / len(recent_list), 1)
        avg_risk = round(sum(r["risk_score"] for r in recent_list) / len(recent_list), 1)
    else:
        avg_blink, avg_dist, avg_risk = 0.0, 0.0, 0.0

    # Aggregate into up to 6 clean chronological buckets for the minimalist stem chart
    buckets = []
    if recent_list:
        step = max(1, len(recent_list) // 6)
        for i in range(0, len(recent_list), step):
            chunk = recent_list[i : i + step]
            label = chunk[-1]["ts"][11:16]
            b_avg = round(sum(c["blink_rate_1m"] for c in chunk) / len(chunk), 1)
            r_avg = round(sum(c["risk_score"] for c in chunk) / len(chunk), 1)
            buckets.append({"label": label, "blink_rate": b_avg, "risk_score": r_avg})
        buckets = buckets[-6:]

    return {
        "sample_count": int(sample_count),
        "micro_breaks_done": int(rest_count),
        "feedback_count": int(fb_count),
        "avg_blink_rate": avg_blink,
        "avg_viewing_dist": avg_dist,
        "avg_risk_score": avg_risk,
        "buckets": buckets,
    }


def clear_all_records(db_path: Path = DEFAULT_DB_PATH) -> None:
    init_db(db_path)
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM minute_features;
            DELETE FROM interventions;
            DELETE FROM user_feedback;
            DELETE FROM sessions;
            """
        )
        conn.execute(
            "UPDATE calibration_profiles SET bias_offset = 0.0, calibrated = 0, updated_at = ? WHERE id = 1",
            (now,),
        )
