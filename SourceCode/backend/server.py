"""Glint V1.0 — Local Starlette ASGI Backend & iOS Frontend Server."""

from __future__ import annotations

import csv
import io
import socket
from pathlib import Path
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import database as db
from .inference import engine

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT / "SourceCode" / "frontend"


def _detect_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


async def api_health(request: Request) -> JSONResponse:
    meta = engine.metadata
    return JSONResponse(
        {
            "status": "ok",
            "app": "Glint",
            "version": "3.0.0",
            "model": meta["selected_model"],
            "privacy_mode": "local_only_zero_upload",
        }
    )


async def api_lan_info(request: Request) -> JSONResponse:
    ip = _detect_lan_ip()
    return JSONResponse({"lan_ip": ip, "iphone_https_url": f"https://{ip}:8443"})


async def api_export_csv(request: Request) -> PlainTextResponse:
    db.init_db()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ts", "blink_rate_1m", "viewing_dist_cm", "perclos_1m", "risk_score", "state_band", "confidence"])
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT ts, blink_rate_1m, viewing_dist_cm, perclos_1m, risk_score, state_band, confidence FROM minute_features ORDER BY id ASC"
        ).fetchall()
        for r in rows:
            writer.writerow([r["ts"], r["blink_rate_1m"], r["viewing_dist_cm"], r["perclos_1m"], r["risk_score"], r["state_band"], r["confidence"]])
    return PlainTextResponse(
        buf.getvalue(),
        headers={"Content-Disposition": 'attachment; filename="glint_local_records.csv"'},
        media_type="text/csv; charset=utf-8",
    )


async def api_model_summary(request: Request) -> JSONResponse:
    return JSONResponse(engine.metadata)


async def api_profile(request: Request) -> JSONResponse:
    if request.method == "GET":
        return JSONResponse(db.get_profile())
    body = await request.json()
    return JSONResponse(db.update_profile(body))


async def api_session_start(request: Request) -> JSONResponse:
    body = await request.json()
    scene_mode = str(body.get("scene_mode", "阅读"))
    camera_mode = str(body.get("camera_mode", "webcam"))
    sid = db.create_session(scene_mode, camera_mode)
    return JSONResponse({"session_id": sid})


async def api_predict(request: Request) -> JSONResponse:
    body = await request.json()
    features = body.get("features", {})
    confidence = float(body.get("confidence", 1.0))
    session_id = body.get("session_id")
    persist = bool(body.get("persist", True))

    profile = db.get_profile()
    scene_mode = str(body.get("scene_mode") or profile["scene_mode"])
    result = engine.predict(
        features=features,
        bias_offset=float(profile["bias_offset"]),
        scene_mode=scene_mode,
        confidence=confidence,
    )

    if persist and result["risk_score"] is not None:
        db.record_feature(
            session_id=session_id,
            features=features,
            risk_score=float(result["risk_score"]),
            state_band=str(result["state_band"]),
            confidence=confidence,
        )

    result["bias_offset"] = float(profile["bias_offset"])
    result["scene_mode"] = scene_mode
    return JSONResponse(result)


async def api_feedback(request: Request) -> JSONResponse:
    body = await request.json()
    res = db.record_feedback_and_calibrate(
        session_id=body.get("session_id"),
        feedback_type=str(body.get("feedback_type", "not_tired")),
        risk_at_feedback=float(body.get("risk_at_feedback", 0.0)),
        reasons=list(body.get("reasons", [])),
    )
    return JSONResponse(res)


async def api_insights(request: Request) -> JSONResponse:
    return JSONResponse(db.get_insights())


async def api_clear_data(request: Request) -> JSONResponse:
    db.clear_all_records()
    return JSONResponse({"cleared": True, "profile": db.get_profile()})


def create_app() -> Starlette:
    db.init_db()
    engine.load()
    routes = [
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/lan-info", api_lan_info, methods=["GET"]),
        Route("/api/model/summary", api_model_summary, methods=["GET"]),
        Route("/api/profile", api_profile, methods=["GET", "POST"]),
        Route("/api/session/start", api_session_start, methods=["POST"]),
        Route("/api/predict", api_predict, methods=["POST"]),
        Route("/api/feedback", api_feedback, methods=["POST"]),
        Route("/api/insights", api_insights, methods=["GET"]),
        Route("/api/data/export", api_export_csv, methods=["GET"]),
        Route("/api/data/clear", api_clear_data, methods=["POST"]),
        Mount("/", app=StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend"),
    ]
    return Starlette(debug=False, routes=routes)


app = create_app()
