"""
SmartFactory Japan - Unified Safety Monitoring Dashboard Server.

Serves an industrial-grade web dashboard aggregating:
- PPE compliance analytics (safety_events_*.csv)
- Worker & forklift tracking trajectories (stage1/stage2/forklift CSVs)
- Restricted zone polygon & violation logs (restricted_zones.json + violations CSV)
- Live / simulated 3D digital twin detection feed (/api/detections)
- Analyzed video library with OpenCV JPEG/MJPEG streaming (supports FMP4/mp4v)
- Async video upload & safety_analyzer.py execution queue
- Reports, live session logs, and AI model inventory

Run:
    python backend/safety_dashboard.py
    # Optional: --host 127.0.0.1 --port 5000 --live-api http://127.0.0.1:5001/api/detections
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from collections import Counter
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any

import cv2
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
BACKEND_DIR = Path(__file__).resolve().parent
BASE_DIR = BACKEND_DIR.parent
FRONTEND_DIR = BASE_DIR / "frontend"
TEMPLATE_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
BACKEND_OUTPUT_DIR = BACKEND_DIR / "outputs"
REPORTS_DIR = BASE_DIR / "reports"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "dashboard.db"
ZONES_FILE = BASE_DIR / "restricted_zones.json"
ANALYZER_SCRIPT = BACKEND_DIR / "safety_analyzer.py"

for _d in (UPLOAD_DIR, OUTPUT_DIR, BACKEND_OUTPUT_DIR, REPORTS_DIR, TEMPLATE_DIR, STATIC_DIR, DATA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

ALLOWED_VIDEO_EXTENSIONS = {"mp4", "avi", "mov", "mkv"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DEFAULT_ADMIN_EMAIL = os.environ.get("SFJ_ADMIN_EMAIL", "admin@smartfactory.jp")
DEFAULT_ADMIN_PASSWORD = os.environ.get("SFJ_ADMIN_PASSWORD", "Safety@2026")
DEFAULT_ADMIN_NAME = "Kenji Takahashi"
SECRET_KEY_FILE = DATA_DIR / ".secret_key"


def _load_secret_key() -> str:
    env_key = os.environ.get("SFJ_SECRET_KEY")
    if env_key:
        return env_key
    if SECRET_KEY_FILE.is_file():
        return SECRET_KEY_FILE.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    SECRET_KEY_FILE.write_text(key, encoding="utf-8")
    return key


app = Flask(
    __name__,
    template_folder=str(TEMPLATE_DIR),
    static_folder=str(STATIC_DIR),
)
CORS(app, supports_credentials=True)
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024
app.config["SECRET_KEY"] = _load_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)


# ---------------------------------------------------------------------------
# SQLite User Authentication Store
# ---------------------------------------------------------------------------
def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'Safety Operator',
                created_at TEXT NOT NULL,
                last_login TEXT
            )
            """
        )
        cur = conn.execute("SELECT id FROM users WHERE lower(email) = ?", (DEFAULT_ADMIN_EMAIL.lower(),))
        if cur.fetchone() is None:
            conn.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    DEFAULT_ADMIN_NAME,
                    DEFAULT_ADMIN_EMAIL.lower(),
                    generate_password_hash(DEFAULT_ADMIN_PASSWORD),
                    "Safety Director",
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        conn.commit()


def _current_user() -> dict[str, Any] | None:
    uid = session.get("user_id")
    if not uid:
        return None
    with _get_db() as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, created_at, last_login FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
    if row is None:
        session.clear()
        return None
    parts = [p for p in row["full_name"].strip().split() if p]
    initials = "".join(p[0].upper() for p in parts[:2]) or row["email"][0].upper()
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "role": row["role"],
        "initials": initials,
        "created_at": row["created_at"],
        "last_login": row["last_login"],
    }


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if _current_user() is None:
            if request.path.startswith("/api/") or request.path.startswith("/download/") or request.path.startswith("/outputs/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)
    return wrapper


init_db()

# ---------------------------------------------------------------------------
# Live detections state (compatible with api_server.py)
# ---------------------------------------------------------------------------
_det_lock = threading.Lock()
_live_detections: dict[str, Any] = {
    "workers": [],
    "forklifts": [],
    "ts": 0.0,
    "source": "simulation",
}
_external_live_api: str | None = None

# ---------------------------------------------------------------------------
# Background video analysis job queue
# ---------------------------------------------------------------------------
_jobs_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_video_meta_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_video_cache_lock = threading.Lock()


def _safe_child(parent: Path, relative: str) -> Path:
    """Resolve a path strictly inside parent or abort 404."""
    target = (parent / relative).resolve()
    parent_resolved = parent.resolve()
    if parent_resolved not in target.parents and target != parent_resolved:
        abort(403)
    if not target.is_file():
        abort(404)
    return target


def _read_csv_rows(path: Path, max_rows: int | None = None) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        return [], []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        headers = list(reader.fieldnames or [])
        rows: list[dict[str, str]] = []
        for idx, row in enumerate(reader):
            if max_rows is not None and idx >= max_rows:
                break
            rows.append(row)
    return headers, rows


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _pct(good: int, bad: int) -> float:
    total = good + bad
    if total <= 0:
        return 100.0
    return round((good / total) * 100.0, 1)


def _get_video_meta(path: Path) -> dict[str, Any]:
    stat = path.stat()
    key = str(path)
    with _video_cache_lock:
        cached = _video_meta_cache.get(key)
        if cached and cached[0] == stat.st_mtime:
            return cached[1]

    cap = cv2.VideoCapture(str(path))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) if cap.isOpened() else 0
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) if cap.isOpened() else 0
    fps = float(cap.get(cv2.CAP_PROP_FPS)) if cap.isOpened() else 0.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.isOpened() else 0
    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC)) if cap.isOpened() else 0
    cap.release()

    codec = "".join(chr((fourcc >> (8 * i)) & 0xFF) for i in range(4)).strip() or "unknown"
    duration = round(frames / fps, 1) if fps > 0 and frames > 0 else 0.0

    meta = {
        "name": path.name,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
        "width": width,
        "height": height,
        "fps": round(fps, 1),
        "frames": frames,
        "duration_s": duration,
        "codec": codec,
        "download_url": f"/outputs/{path.name}",
        "thumb_url": f"/api/video/{path.name}/frame?index={min(max(frames // 4, 0), max(frames - 1, 0))}&w=480",
        "stream_url": f"/api/video/{path.name}/stream",
    }
    with _video_cache_lock:
        _video_meta_cache[key] = (stat.st_mtime, meta)
    return meta


def _find_ppe_csvs() -> list[Path]:
    files = list(OUTPUT_DIR.glob("safety_events_*.csv"))
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def _summarize_ppe(csv_path: Path, max_points: int = 180) -> dict[str, Any]:
    headers, rows = _read_csv_rows(csv_path)
    if not rows:
        return {"file": csv_path.name, "frames": 0, "summary": {}, "series": [], "peaks": []}

    totals = Counter()
    peak_missing_helmet = {"frame": 0, "time": 0.0, "count": 0}
    peak_missing_vest = {"frame": 0, "time": 0.0, "count": 0}
    peak_persons = {"frame": 0, "time": 0.0, "count": 0}
    high_risk_frames: list[dict[str, Any]] = []

    for r in rows:
        frame = _to_int(r.get("Frame"))
        t = _to_float(r.get("Time_Seconds"))
        p = _to_int(r.get("Persons"))
        h = _to_int(r.get("Helmets"))
        nh = _to_int(r.get("Missing_Helmets"))
        v = _to_int(r.get("Safety_Vests"))
        nv = _to_int(r.get("Missing_Vests"))
        m = _to_int(r.get("Masks"))
        nm = _to_int(r.get("Missing_Masks"))

        totals["persons"] += p
        totals["helmets"] += h
        totals["missing_helmets"] += nh
        totals["vests"] += v
        totals["missing_vests"] += nv
        totals["masks"] += m
        totals["missing_masks"] += nm

        if nh > peak_missing_helmet["count"]:
            peak_missing_helmet = {"frame": frame, "time": round(t, 2), "count": nh}
        if nv > peak_missing_vest["count"]:
            peak_missing_vest = {"frame": frame, "time": round(t, 2), "count": nv}
        if p > peak_persons["count"]:
            peak_persons = {"frame": frame, "time": round(t, 2), "count": p}

        risk = nh + nv + nm
        if risk >= 5:
            high_risk_frames.append({
                "frame": frame,
                "time_s": round(t, 2),
                "persons": p,
                "missing_helmets": nh,
                "missing_vests": nv,
                "missing_masks": nm,
                "risk_score": risk,
            })

    # Bucket downsample for crisp, fast charts
    step = max(1, math.ceil(len(rows) / max_points))
    series = []
    for i in range(0, len(rows), step):
        chunk = rows[i : i + step]
        n = len(chunk)
        series.append({
            "frame": _to_int(chunk[0].get("Frame")),
            "time_s": round(_to_float(chunk[0].get("Time_Seconds")), 2),
            "persons": round(sum(_to_int(c.get("Persons")) for c in chunk) / n, 2),
            "helmets": round(sum(_to_int(c.get("Helmets")) for c in chunk) / n, 2),
            "missing_helmets": round(sum(_to_int(c.get("Missing_Helmets")) for c in chunk) / n, 2),
            "vests": round(sum(_to_int(c.get("Safety_Vests")) for c in chunk) / n, 2),
            "missing_vests": round(sum(_to_int(c.get("Missing_Vests")) for c in chunk) / n, 2),
            "masks": round(sum(_to_int(c.get("Masks")) for c in chunk) / n, 2),
            "missing_masks": round(sum(_to_int(c.get("Missing_Masks")) for c in chunk) / n, 2),
        })

    helmet_rate = _pct(totals["helmets"], totals["missing_helmets"])
    vest_rate = _pct(totals["vests"], totals["missing_vests"])
    mask_rate = _pct(totals["masks"], totals["missing_masks"])
    overall_good = totals["helmets"] + totals["vests"] + totals["masks"]
    overall_bad = totals["missing_helmets"] + totals["missing_vests"] + totals["missing_masks"]
    overall_rate = _pct(overall_good, overall_bad)

    high_risk_frames.sort(key=lambda x: (-x["risk_score"], x["frame"]))

    return {
        "file": csv_path.name,
        "download_url": f"/outputs/{csv_path.name}",
        "frames": len(rows),
        "duration_s": round(_to_float(rows[-1].get("Time_Seconds")), 2),
        "bucket_size": step,
        "summary": {
            "persons": totals["persons"],
            "helmets": totals["helmets"],
            "missing_helmets": totals["missing_helmets"],
            "vests": totals["vests"],
            "missing_vests": totals["missing_vests"],
            "masks": totals["masks"],
            "missing_masks": totals["missing_masks"],
            "helmet_compliance": helmet_rate,
            "vest_compliance": vest_rate,
            "mask_compliance": mask_rate,
            "overall_compliance": overall_rate,
            "avg_persons_per_frame": round(totals["persons"] / len(rows), 2),
            "peak_missing_helmet": peak_missing_helmet,
            "peak_missing_vest": peak_missing_vest,
            "peak_persons": peak_persons,
            "high_risk_frame_count": len(high_risk_frames),
        },
        "series": series,
        "top_risk_events": high_risk_frames[:25],
    }


def _load_zones() -> dict[str, Any]:
    if not ZONES_FILE.is_file():
        return {"zones": [], "violations": []}

    with ZONES_FILE.open("r", encoding="utf-8") as f:
        zone_data = json.load(f)

    zones_list = zone_data if isinstance(zone_data, list) else [zone_data]
    _, viol_rows = _read_csv_rows(REPORTS_DIR / "restricted_zone_violations.csv")
    return {
        "zones": zones_list,
        "violations": viol_rows,
        "violation_count": len(viol_rows),
    }


def _load_tracking() -> dict[str, Any]:
    # Stage 1 worker tracking
    _, s1_rows = _read_csv_rows(REPORTS_DIR / "stage1_tracking_data.csv")
    s1_tracks: dict[str, list[dict[str, Any]]] = {}
    s1_conf: list[float] = []
    for r in s1_rows:
        tid = r.get("Track_ID", "0")
        conf = _to_float(r.get("Confidence"))
        s1_conf.append(conf)
        s1_tracks.setdefault(tid, []).append({
            "frame": _to_int(r.get("Frame")),
            "t": _to_float(r.get("Timestamp_Seconds")),
            "x": _to_int(r.get("Center_X")),
            "y": _to_int(r.get("Center_Y")),
            "conf": round(conf, 3),
            "type": r.get("Object_Type", "WORKER"),
        })

    # Stage 2 worker/forklift tracking
    _, s2_rows = _read_csv_rows(REPORTS_DIR / "stage2_forklift_tracking.csv")
    s2_tracks: dict[str, dict[str, Any]] = {}
    s2_counts = Counter()
    for r in s2_rows:
        obj = r.get("object", "person")
        tid = f"{obj}_{r.get('track_id', '0')}"
        s2_counts[obj] += 1
        entry = s2_tracks.setdefault(tid, {
            "id": r.get("track_id", "0"),
            "object": obj,
            "points": [],
        })
        entry["points"].append({
            "frame": _to_int(r.get("frame")),
            "t": _to_float(r.get("time_seconds")),
            "x": _to_int(r.get("center_x")),
            "y": _to_int(r.get("center_y")),
            "conf": round(_to_float(r.get("confidence")), 3),
        })

    # Forklift Stage 3 bounding box detections
    _, fl_rows = _read_csv_rows(OUTPUT_DIR / "forklift_tracking_report.csv")
    forklift_detections = []
    for r in fl_rows:
        forklift_detections.append({
            "frame": _to_int(r.get("Frame")),
            "id": r.get("Forklift_ID", "0"),
            "conf": round(_to_float(r.get("Confidence")), 3),
            "x1": _to_int(r.get("X1")),
            "y1": _to_int(r.get("Y1")),
            "x2": _to_int(r.get("X2")),
            "y2": _to_int(r.get("Y2")),
        })

    # Proximity report
    _, prox_rows = _read_csv_rows(OUTPUT_DIR / "worker_forklift_safety_report.csv")

    return {
        "stage1": {
            "rows": len(s1_rows),
            "unique_workers": len(s1_tracks),
            "avg_confidence": round(sum(s1_conf) / len(s1_conf), 3) if s1_conf else 0.0,
            "tracks": [
                {"id": tid, "object": "worker", "points": pts}
                for tid, pts in s1_tracks.items()
            ],
        },
        "stage2": {
            "rows": len(s2_rows),
            "object_counts": dict(s2_counts),
            "unique_tracks": len(s2_tracks),
            "tracks": list(s2_tracks.values()),
        },
        "forklift_report": {
            "rows": len(forklift_detections),
            "unique_ids": len({d["id"] for d in forklift_detections}),
            "avg_confidence": round(
                sum(d["conf"] for d in forklift_detections) / len(forklift_detections), 3
            ) if forklift_detections else 0.0,
            "detections": forklift_detections,
        },
        "proximity": {
            "rows": len(prox_rows),
            "danger_events": sum(1 for r in prox_rows if str(r.get("Safety_Status", "")).upper() == "DANGER"),
            "events": prox_rows[:50],
        },
    }


def _list_models() -> list[dict[str, Any]]:
    models = []
    seen = set()
    for folder in (BASE_DIR, BACKEND_DIR, BASE_DIR / "weights" / "clip"):
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.pt")):
            key = (p.name, p.stat().st_size)
            rel = str(p.relative_to(BASE_DIR)).replace("\\", "/")
            models.append({
                "name": p.name,
                "path": rel,
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "duplicate": key in seen,
            })
            seen.add(key)
    return models


def _list_reports() -> list[dict[str, Any]]:
    entries = []
    sources = [
        ("outputs", OUTPUT_DIR, "PPE / Forklift"),
        ("reports", REPORTS_DIR, "Tracking / Zones"),
        ("backend_outputs", BACKEND_OUTPUT_DIR, "Live Webcam"),
    ]
    for group, folder, category in sources:
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.csv"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                with p.open("r", encoding="utf-8", errors="replace") as f:
                    line_count = max(sum(1 for _ in f) - 1, 0)
            except OSError:
                line_count = 0
            entries.append({
                "group": group,
                "category": category,
                "name": p.name,
                "rows": line_count,
                "size_kb": round(p.stat().st_size / 1024, 1),
                "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                "preview_url": f"/api/report/{group}/{p.name}",
                "download_url": f"/download/{group}/{p.name}",
            })
    return entries


# ---------------------------------------------------------------------------
# Routes: Authentication & Dashboard UI
# ---------------------------------------------------------------------------
@app.route("/login")
def login_page():
    if _current_user() is not None:
        return redirect(url_for("index"))
    return render_template("login.html", demo_email=DEFAULT_ADMIN_EMAIL)


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    remember = bool(data.get("remember", True))

    if not email or not password:
        return jsonify({"error": "Please enter both email and password."}), 400

    with _get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE lower(email) = ?", (email,)).fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            return jsonify({"error": "Invalid email or password."}), 401
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
        conn.commit()

    session.clear()
    session["user_id"] = row["id"]
    session.permanent = remember
    return jsonify({"ok": True, "user": _current_user(), "redirect": url_for("index")})


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    role = str(data.get("role", "Safety Operator")).strip() or "Safety Operator"

    if len(full_name) < 2:
        return jsonify({"error": "Please enter your full name."}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    allowed_roles = {"Safety Operator", "Safety Engineer", "Floor Supervisor", "Safety Director"}
    if role not in allowed_roles:
        role = "Safety Operator"

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with _get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, created_at, last_login)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (full_name, email, generate_password_hash(password), role, now, now),
            )
            conn.commit()
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with that email already exists."}), 409

    session.clear()
    session["user_id"] = user_id
    session.permanent = True
    return jsonify({"ok": True, "user": _current_user(), "redirect": url_for("index")}), 201


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.clear()
    return jsonify({"ok": True, "redirect": url_for("login_page")})


@app.route("/api/auth/me")
def api_auth_me():
    user = _current_user()
    if user is None:
        return jsonify({"authenticated": False, "user": None}), 401
    return jsonify({"authenticated": True, "user": user})


@app.route("/")
@login_required
def index():
    return render_template("index.html", user=_current_user())


# ---------------------------------------------------------------------------
# Routes: Overview & Analytics APIs
# ---------------------------------------------------------------------------
@app.route("/api/overview")
@login_required
def api_overview():
    ppe_files = _find_ppe_csvs()
    ppe = _summarize_ppe(ppe_files[0], max_points=60) if ppe_files else None
    zones = _load_zones()
    tracking = _load_tracking()
    reports = _list_reports()
    models = _list_models()
    videos = sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    uploads = sorted(UPLOAD_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    live_logs = sorted(BACKEND_OUTPUT_DIR.glob("live_safety_*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)

    # Recent unified alert timeline
    alerts = []
    for v in zones["violations"]:
        alerts.append({
            "severity": "crit",
            "source": "Restricted Zone",
            "title": v.get("Event", "Zone Entry"),
            "detail": f"Worker #{v.get('Worker_ID', '?')} · Frame {v.get('Frame_Number', '?')}",
            "time": v.get("Timestamp", f"{v.get('Timestamp_Seconds', '?')}s"),
        })
    if ppe and ppe.get("top_risk_events"):
        for ev in ppe["top_risk_events"][:6]:
            parts = []
            if ev["missing_helmets"]:
                parts.append(f"{ev['missing_helmets']} no helmet")
            if ev["missing_vests"]:
                parts.append(f"{ev['missing_vests']} no vest")
            if ev["missing_masks"]:
                parts.append(f"{ev['missing_masks']} no mask")
            alerts.append({
                "severity": "warn" if ev["risk_score"] < 8 else "crit",
                "source": "PPE Analyzer",
                "title": f"Multiple missing PPE ({ev['persons']} persons)",
                "detail": ", ".join(parts) + f" · Frame {ev['frame']}",
                "time": f"{ev['time_s']}s",
            })

    return jsonify({
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "kpis": {
            "overall_ppe_compliance": ppe["summary"]["overall_compliance"] if ppe else None,
            "helmet_compliance": ppe["summary"]["helmet_compliance"] if ppe else None,
            "vest_compliance": ppe["summary"]["vest_compliance"] if ppe else None,
            "mask_compliance": ppe["summary"]["mask_compliance"] if ppe else None,
            "total_person_detections": ppe["summary"]["persons"] if ppe else 0,
            "missing_helmet_events": ppe["summary"]["missing_helmets"] if ppe else 0,
            "missing_vest_events": ppe["summary"]["missing_vests"] if ppe else 0,
            "missing_mask_events": ppe["summary"]["missing_masks"] if ppe else 0,
            "zone_violations": zones["violation_count"],
            "tracked_workers_s1": tracking["stage1"]["unique_workers"],
            "tracked_objects_s2": tracking["stage2"]["unique_tracks"],
            "forklift_detections": tracking["forklift_report"]["rows"],
            "analyzed_videos": len(videos),
            "uploaded_videos": len(uploads),
            "csv_reports": len(reports),
            "live_sessions": len(live_logs),
            "models_count": len([m for m in models if not m["duplicate"]]),
        },
        "ppe_preview": ppe,
        "zone_count": len(zones["zones"]),
        "alerts": alerts[:10],
        "videos": [_get_video_meta(v) for v in videos[:4]],
    })


@app.route("/api/ppe")
@login_required
def api_ppe():
    ppe_files = _find_ppe_csvs()
    if not ppe_files:
        return jsonify({"files": [], "data": None})

    requested = request.args.get("file")
    selected = ppe_files[0]
    if requested:
        candidate = _safe_child(OUTPUT_DIR, requested)
        selected = candidate

    max_points = max(20, min(_to_int(request.args.get("points"), 180), 600))
    return jsonify({
        "files": [
            {
                "name": p.name,
                "size_kb": round(p.stat().st_size / 1024, 1),
                "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
            for p in ppe_files
        ],
        "data": _summarize_ppe(selected, max_points=max_points),
    })


@app.route("/api/tracking")
@login_required
def api_tracking():
    return jsonify(_load_tracking())


@app.route("/api/zones")
@login_required
def api_zones():
    return jsonify(_load_zones())


@app.route("/api/reports")
@login_required
def api_reports():
    return jsonify({
        "reports": _list_reports(),
        "models": _list_models(),
    })


@app.route("/api/report/<group>/<filename>")
@login_required
def api_report_preview(group: str, filename: str):
    folder_map = {
        "outputs": OUTPUT_DIR,
        "reports": REPORTS_DIR,
        "backend_outputs": BACKEND_OUTPUT_DIR,
    }
    folder = folder_map.get(group)
    if folder is None:
        abort(404)
    path = _safe_child(folder, filename)
    limit = max(1, min(_to_int(request.args.get("limit"), 150), 1000))
    headers, rows = _read_csv_rows(path, max_rows=limit)
    return jsonify({
        "name": path.name,
        "group": group,
        "headers": headers,
        "rows": rows,
        "truncated": len(rows) >= limit,
        "download_url": f"/download/{group}/{path.name}",
    })


@app.route("/download/<group>/<filename>")
@login_required
def download_report(group: str, filename: str):
    folder_map = {
        "outputs": OUTPUT_DIR,
        "reports": REPORTS_DIR,
        "backend_outputs": BACKEND_OUTPUT_DIR,
    }
    folder = folder_map.get(group)
    if folder is None:
        abort(404)
    path = _safe_child(folder, filename)
    return send_file(path, as_attachment=True, download_name=path.name)


# ---------------------------------------------------------------------------
# Routes: Live Detections (3D Digital Twin)
# ---------------------------------------------------------------------------
@app.route("/api/detections", methods=["GET", "POST"])
def api_detections():
    if request.method == "POST":
        # Allow authenticated session or localhost YOLO detector process
        if _current_user() is None and request.remote_addr not in ("127.0.0.1", "::1"):
            return jsonify({"error": "Authentication required."}), 401
        payload = request.get_json(silent=True) or {}
        with _det_lock:
            _live_detections["workers"] = payload.get("workers", [])
            _live_detections["forklifts"] = payload.get("forklifts", [])
            _live_detections["ts"] = time.time()
            _live_detections["source"] = "live"
        return jsonify({"ok": True})

    if _current_user() is None and request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Authentication required."}), 401

    # Optional proxy to an external api_server.py instance
    if _external_live_api:
        try:
            with urllib.request.urlopen(_external_live_api, timeout=0.6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                data["source"] = "external_live"
                return jsonify(data)
        except Exception:
            pass

    with _det_lock:
        age = time.time() - _live_detections["ts"] if _live_detections["ts"] else 9999
        if _live_detections["source"] == "live" and age < 5.0:
            return jsonify(dict(_live_detections))

    return jsonify({
        "workers": [],
        "forklifts": [],
        "ts": time.time(),
        "source": "simulation",
    })


# ---------------------------------------------------------------------------
# Routes: Video Library & OpenCV Streaming (handles FMP4/mp4v cleanly)
# ---------------------------------------------------------------------------
@app.route("/api/media")
@login_required
def api_media():
    videos = sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    uploads = sorted(UPLOAD_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)

    images = []
    for p in sorted(OUTPUT_DIR.rglob("*.jpg")):
        rel = str(p.relative_to(OUTPUT_DIR)).replace("\\", "/")
        images.append({
            "name": p.name,
            "path": rel,
            "url": f"/outputs/{rel}",
            "size_kb": round(p.stat().st_size / 1024, 1),
        })

    return jsonify({
        "videos": [_get_video_meta(v) for v in videos],
        "uploads": [
            {
                "name": u.name,
                "size_mb": round(u.stat().st_size / (1024 * 1024), 2),
                "modified": datetime.fromtimestamp(u.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
            for u in uploads
        ],
        "images": images,
    })


@app.route("/api/video/<filename>/frame")
@login_required
def api_video_frame(filename: str):
    path = _safe_child(OUTPUT_DIR, filename)
    index = max(0, _to_int(request.args.get("index"), 0))
    target_w = _to_int(request.args.get("w"), 960)
    target_w = max(240, min(target_w, 1920))

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        abort(500)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total > 0:
        index = min(index, total - 1)
    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        abort(404)

    h, w = frame.shape[:2]
    if w > target_w:
        scale = target_w / float(w)
        frame = cv2.resize(frame, (target_w, int(h * scale)), interpolation=cv2.INTER_AREA)

    ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not ok_enc:
        abort(500)
    return Response(buf.tobytes(), mimetype="image/jpeg", headers={"Cache-Control": "public, max-age=60"})


@app.route("/api/video/<filename>/stream")
@login_required
def api_video_stream(filename: str):
    path = _safe_child(OUTPUT_DIR, filename)
    start_frame = max(0, _to_int(request.args.get("start"), 0))
    max_w = max(320, min(_to_int(request.args.get("w"), 960), 1280))

    def generate():
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = 1 if fps <= 25 else 2
        delay = max(0.03, (step / fps))
        if start_frame > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                if step > 1:
                    for _ in range(step - 1):
                        cap.grab()
                h, w = frame.shape[:2]
                if w > max_w:
                    scale = max_w / float(w)
                    frame = cv2.resize(frame, (max_w, int(h * scale)), interpolation=cv2.INTER_AREA)
                ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
                if not ok_enc:
                    continue
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
                )
                time.sleep(delay)
        finally:
            cap.release()

    return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/outputs/<path:filename>")
@login_required
def serve_output(filename: str):
    path = _safe_child(OUTPUT_DIR, filename)
    return send_from_directory(str(path.parent), path.name)


# ---------------------------------------------------------------------------
# Routes: Async Video Safety Analysis Jobs
# ---------------------------------------------------------------------------
def _run_analysis_job(job_id: str, video_path: Path):
    cmd = [sys.executable, str(ANALYZER_SCRIPT), "--source", str(video_path), "--output", str(OUTPUT_DIR)]
    with _jobs_lock:
        _jobs[job_id]["status"] = "running"
        _jobs[job_id]["started_at"] = datetime.now().strftime("%H:%M:%S")
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip()
            if clean:
                lines.append(clean)
                with _jobs_lock:
                    _jobs[job_id]["logs"] = lines[-40:]
                    m = re.search(r"Processed\s+(\d+)/(\d+)", clean)
                    if m and int(m.group(2)) > 0:
                        _jobs[job_id]["progress"] = round(int(m.group(1)) / int(m.group(2)) * 100, 1)
        rc = proc.wait()
        with _jobs_lock:
            _jobs[job_id]["finished_at"] = datetime.now().strftime("%H:%M:%S")
            if rc == 0:
                _jobs[job_id]["status"] = "completed"
                _jobs[job_id]["progress"] = 100.0
            else:
                _jobs[job_id]["status"] = "failed"
                _jobs[job_id]["error"] = f"Process exited with code {rc}"
    except Exception as exc:
        with _jobs_lock:
            _jobs[job_id]["status"] = "failed"
            _jobs[job_id]["error"] = str(exc)
            _jobs[job_id]["finished_at"] = datetime.now().strftime("%H:%M:%S")


@app.route("/api/analyze", methods=["POST"])
@login_required
def api_analyze():
    if "video" not in request.files:
        return jsonify({"error": "Please select a video file."}), 400
    video = request.files["video"]
    if not video.filename:
        return jsonify({"error": "No video selected."}), 400
    ext = video.filename.rsplit(".", 1)[-1].lower() if "." in video.filename else ""
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        return jsonify({"error": "Supported formats: MP4, AVI, MOV, MKV."}), 400
    if not ANALYZER_SCRIPT.is_file():
        return jsonify({"error": "backend/safety_analyzer.py not found."}), 500

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_name = f"factory_{ts}.{ext}"
    video_path = UPLOAD_DIR / saved_name
    video.save(str(video_path))

    job_id = uuid.uuid4().hex[:10]
    job = {
        "id": job_id,
        "filename": saved_name,
        "original_name": video.filename,
        "status": "queued",
        "progress": 0.0,
        "created_at": datetime.now().strftime("%H:%M:%S"),
        "started_at": None,
        "finished_at": None,
        "error": None,
        "logs": [],
    }
    with _jobs_lock:
        _jobs[job_id] = job

    threading.Thread(target=_run_analysis_job, args=(job_id, video_path), daemon=True).start()
    return jsonify(job), 202


@app.route("/api/jobs")
@login_required
def api_jobs():
    with _jobs_lock:
        return jsonify({"jobs": list(reversed(list(_jobs.values())))})


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def main():
    global _external_live_api
    parser = argparse.ArgumentParser(description="SmartFactory Japan Unified Safety Dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument(
        "--live-api",
        default=None,
        help="Optional external api_server.py /api/detections URL (e.g. http://127.0.0.1:5001/api/detections)",
    )
    args = parser.parse_args()
    _external_live_api = args.live_api

    print("==============================================")
    print("  SMART FACTORY JAPAN - SAFETY DASHBOARD")
    print("==============================================")
    print(f"  Dashboard URL : http://{args.host}:{args.port}")
    print(f"  Project root  : {BASE_DIR}")
    if _external_live_api:
        print(f"  Live feed URL : {_external_live_api}")
    print("==============================================")

    app.run(host=args.host, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
