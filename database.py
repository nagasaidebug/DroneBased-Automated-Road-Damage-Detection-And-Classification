import os
import sqlite3
import threading
import datetime
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "road_damage.db")
_LOCK = threading.Lock()


def _connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db():
    with _LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS inspections (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    road_name TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    upload_path TEXT NOT NULL,
                    result_path TEXT DEFAULT '',
                    original_preview_path TEXT DEFAULT '',
                    annotated_preview_path TEXT DEFAULT '',
                    pdf_report_path TEXT DEFAULT '',
                    csv_report_path TEXT DEFAULT '',
                    keyframes_json TEXT DEFAULT '[]',
                    px_per_m REAL,
                    frame_step INTEGER DEFAULT 5,
                    status TEXT NOT NULL DEFAULT 'queued',
                    current_step INTEGER NOT NULL DEFAULT 2,
                    progress REAL NOT NULL DEFAULT 0.0,
                    message TEXT DEFAULT '',
                    error TEXT DEFAULT '',
                    width INTEGER DEFAULT 0,
                    height INTEGER DEFAULT 0,
                    fps REAL DEFAULT 0.0,
                    total_frames INTEGER DEFAULT 1,
                    processed_frames INTEGER DEFAULT 0,
                    device TEXT DEFAULT 'CPU',
                    is_drone INTEGER DEFAULT 0,
                    inference_ms REAL DEFAULT 0.0,
                    pothole_count INTEGER DEFAULT 0,
                    longitudinal_count INTEGER DEFAULT 0,
                    transverse_count INTEGER DEFAULT 0,
                    alligator_count INTEGER DEFAULT 0,
                    severity TEXT DEFAULT 'Low',
                    scene_classes_json TEXT DEFAULT '[]',
                    authority_status TEXT NOT NULL DEFAULT 'Pending Review',
                    authority_assignee TEXT DEFAULT '',
                    authority_notes TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS detections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT NOT NULL,
                    frame_idx INTEGER NOT NULL DEFAULT 0,
                    damage_type TEXT NOT NULL,
                    bbox_x INTEGER NOT NULL,
                    bbox_y INTEGER NOT NULL,
                    bbox_w INTEGER NOT NULL,
                    bbox_h INTEGER NOT NULL,
                    area_px REAL NOT NULL,
                    length_px REAL NOT NULL,
                    width_px REAL NOT NULL,
                    area_display TEXT NOT NULL,
                    length_display TEXT NOT NULL,
                    size_display TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS authority_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assignee TEXT DEFAULT '',
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS officials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    area_keyword TEXT NOT NULL,
                    name TEXT NOT NULL,
                    department TEXT DEFAULT 'Road Maintenance Department',
                    email TEXT NOT NULL,
                    cc_emails TEXT DEFAULT '',
                    is_default INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS email_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT,
                    recipients TEXT NOT NULL,
                    cc TEXT DEFAULT '',
                    subject TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'smtp',
                    status TEXT NOT NULL,
                    error TEXT DEFAULT '',
                    eml_path TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    department TEXT DEFAULT '',
                    area_keyword TEXT DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    user_name TEXT DEFAULT '',
                    user_role TEXT DEFAULT '',
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_det_insp ON detections(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_auth_insp ON authority_logs(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_email_insp ON email_logs(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_act_created ON activity_logs(created_at);
                """
            )
            # Safe migration for existing tables
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(inspections)").fetchall()}
            for col_name, col_def in (
                ("created_by", "INTEGER"),
                ("created_by_name", "TEXT DEFAULT ''"),
                ("district", "TEXT DEFAULT ''"),
                ("mandal", "TEXT DEFAULT ''"),
                ("village", "TEXT DEFAULT ''"),
                ("latitude", "REAL"),
                ("longitude", "REAL"),
                ("damage_category", "TEXT DEFAULT ''"),
                ("verification_status", "TEXT DEFAULT 'Pending Review'"),
                ("verification_remarks", "TEXT DEFAULT ''"),
                ("verified_by", "INTEGER"),
                ("verified_by_name", "TEXT DEFAULT ''"),
                ("verified_at", "TEXT DEFAULT ''"),
            ):
                if col_name not in cols:
                    conn.execute(f"ALTER TABLE inspections ADD COLUMN {col_name} {col_def}")

            ucols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
            for col_name, col_def in (
                ("phone", "TEXT DEFAULT ''"),
                ("district", "TEXT DEFAULT ''"),
                ("mandal", "TEXT DEFAULT ''"),
                ("village", "TEXT DEFAULT ''"),
            ):
                if col_name not in ucols:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS complaints (
                    id TEXT PRIMARY KEY,
                    inspection_id TEXT,
                    citizen_id INTEGER NOT NULL,
                    title TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    damage_category TEXT DEFAULT '',
                    road_name TEXT DEFAULT '',
                    district TEXT DEFAULT '',
                    mandal TEXT DEFAULT '',
                    village TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    latitude REAL,
                    longitude REAL,
                    severity TEXT DEFAULT 'Low',
                    status TEXT NOT NULL DEFAULT 'Submitted',
                    rating INTEGER,
                    feedback TEXT DEFAULT '',
                    reopen_reason TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE SET NULL,
                    FOREIGN KEY (citizen_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS maintenance_teams (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    department TEXT DEFAULT 'PWD',
                    contact_email TEXT DEFAULT '',
                    contact_phone TEXT DEFAULT '',
                    district TEXT DEFAULT '',
                    mandal TEXT DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS work_orders (
                    id TEXT PRIMARY KEY,
                    inspection_id TEXT NOT NULL,
                    complaint_id TEXT,
                    damage_type TEXT DEFAULT '',
                    road_location TEXT DEFAULT '',
                    district TEXT DEFAULT '',
                    mandal TEXT DEFAULT '',
                    village TEXT DEFAULT '',
                    severity TEXT DEFAULT 'Low',
                    team_id INTEGER,
                    assigned_team TEXT DEFAULT '',
                    department TEXT DEFAULT '',
                    priority TEXT DEFAULT 'Medium',
                    deadline TEXT DEFAULT '',
                    instructions TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Pending',
                    rework_reason TEXT DEFAULT '',
                    created_by INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE SET NULL,
                    FOREIGN KEY (team_id) REFERENCES maintenance_teams(id) ON DELETE SET NULL,
                    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS repair_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    work_order_id TEXT NOT NULL,
                    inspection_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    media_type TEXT DEFAULT 'image',
                    notes TEXT DEFAULT '',
                    review_status TEXT NOT NULL DEFAULT 'Pending',
                    review_remarks TEXT DEFAULT '',
                    uploaded_by INTEGER,
                    uploaded_by_name TEXT DEFAULT '',
                    reviewed_by INTEGER,
                    reviewed_at TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (work_order_id) REFERENCES work_orders(id) ON DELETE CASCADE,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    used_at TEXT DEFAULT '',
                    request_ip TEXT DEFAULT '',
                    initiated_by TEXT DEFAULT 'self',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    type TEXT DEFAULT 'info',
                    related_id TEXT DEFAULT '',
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    user_name TEXT DEFAULT '',
                    user_role TEXT DEFAULT '',
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    ip_address TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_comp_citizen ON complaints(citizen_id);
                CREATE INDEX IF NOT EXISTS idx_comp_insp ON complaints(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_wo_insp ON work_orders(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_wo_status ON work_orders(status);
                CREATE INDEX IF NOT EXISTS idx_ev_wo ON repair_evidence(work_order_id);
                CREATE INDEX IF NOT EXISTS idx_prt_user ON password_reset_tokens(user_id);
                CREATE INDEX IF NOT EXISTS idx_prt_hash ON password_reset_tokens(token_hash);
                CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id);
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
                """
            )
            # Safely backfill complaints for existing citizen-owned inspections (preserving real data)
            citizen_insps = conn.execute(
                """
                SELECT i.* FROM inspections i
                JOIN users u ON u.id = i.created_by
                WHERE u.role = 'user'
                  AND NOT EXISTS (SELECT 1 FROM complaints c WHERE c.inspection_id = i.id)
                """
            ).fetchall()
            for row in citizen_insps:
                r = dict(row)
                cid = f"CMP-{r['id'][:8].upper()}"
                st = r.get("authority_status") or "Pending Review"
                c_status = {
                    "Pending Review": "Official Review",
                    "Dispatched": "Maintenance Assigned",
                    "Scheduled": "Maintenance Assigned",
                    "In Repair": "In Progress",
                    "Resolved": "Resolved",
                }.get(st, "Submitted")
                if r.get("status") in ("queued", "processing"):
                    c_status = "AI Processing"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO complaints (
                        id, inspection_id, citizen_id, title, description, damage_category,
                        road_name, district, mandal, village, location, latitude, longitude,
                        severity, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cid, r["id"], r["created_by"],
                        r.get("road_name") or r.get("filename") or "Road Damage Complaint",
                        r.get("notes") or "",
                        r.get("damage_category") or "",
                        r.get("road_name") or "",
                        r.get("district") or "",
                        r.get("mandal") or "",
                        r.get("village") or "",
                        r.get("location") or "",
                        r.get("latitude"),
                        r.get("longitude"),
                        r.get("severity") or "Low",
                        c_status,
                        r.get("created_at") or _now(),
                        r.get("updated_at") or _now(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_inspection(data):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO inspections (
                    id, filename, media_type, road_name, location, notes,
                    district, mandal, village, latitude, longitude, damage_category,
                    upload_path, px_per_m, frame_step, status, current_step,
                    progress, message, created_by, created_by_name, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["id"],
                    data["filename"],
                    data["media_type"],
                    data.get("road_name", ""),
                    data.get("location", ""),
                    data.get("notes", ""),
                    data.get("district", ""),
                    data.get("mandal", ""),
                    data.get("village", ""),
                    data.get("latitude"),
                    data.get("longitude"),
                    data.get("damage_category", ""),
                    data["upload_path"],
                    data.get("px_per_m"),
                    int(data.get("frame_step", 5)),
                    "queued",
                    2,
                    0.05,
                    "Uploaded via Web UI — queued for processing",
                    data.get("created_by"),
                    data.get("created_by_name", ""),
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO authority_logs (inspection_id, status, assignee, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (data["id"], "Pending Review", "", "Inspection created from web upload.", now),
            )
            conn.commit()
        finally:
            conn.close()


_INSPECTION_COLUMNS = {
    "filename", "media_type", "road_name", "location", "notes",
    "upload_path", "result_path", "original_preview_path", "annotated_preview_path",
    "pdf_report_path", "csv_report_path", "keyframes_json", "px_per_m",
    "frame_step", "status", "current_step", "progress", "message", "error",
    "width", "height", "fps", "total_frames", "processed_frames", "device",
    "is_drone", "inference_ms", "pothole_count", "longitudinal_count",
    "transverse_count", "alligator_count", "severity", "scene_classes_json",
    "authority_status", "authority_assignee", "authority_notes",
    "district", "mandal", "village", "latitude", "longitude", "damage_category",
    "verification_status", "verification_remarks", "verified_by", "verified_by_name", "verified_at",
    "created_by", "created_by_name", "updated_at",
}

_USER_COLUMNS = {
    "name", "email", "password_hash", "role", "department", "phone",
    "area_keyword", "district", "mandal", "village", "is_active", "last_login_at",
}


def update_inspection(inspection_id, **fields):
    if not fields:
        return
    invalid = set(fields.keys()) - _INSPECTION_COLUMNS
    if invalid:
        raise ValueError(f"Invalid inspection column(s): {', '.join(sorted(invalid))}")
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [inspection_id]
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(f"UPDATE inspections SET {cols} WHERE id = ?", vals)
            conn.commit()
        finally:
            conn.close()


def replace_detections(inspection_id, rows):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM detections WHERE inspection_id = ?", (inspection_id,))
            conn.executemany(
                """
                INSERT INTO detections (
                    inspection_id, frame_idx, damage_type,
                    bbox_x, bbox_y, bbox_w, bbox_h,
                    area_px, length_px, width_px,
                    area_display, length_display, size_display
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
        finally:
            conn.close()


def _row_to_dict(row):
    if row is None:
        return None
    d = dict(row)
    for key in ("keyframes_json", "scene_classes_json"):
        if key in d:
            out_key = key.replace("_json", "")
            try:
                d[out_key] = json.loads(d[key] or "[]")
            except Exception:
                d[out_key] = []
    d["is_drone"] = bool(d.get("is_drone", 0))
    return d


def get_inspection(inspection_id, include_detections=True):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if not row:
                return None
            rec = _row_to_dict(row)
            if include_detections:
                drows = conn.execute(
                    "SELECT * FROM detections WHERE inspection_id = ? ORDER BY frame_idx ASC, area_px DESC",
                    (inspection_id,),
                ).fetchall()
                rec["detections"] = [dict(r) for r in drows]
                arows = conn.execute(
                    "SELECT * FROM authority_logs WHERE inspection_id = ? ORDER BY id DESC",
                    (inspection_id,),
                ).fetchall()
                rec["authority_logs"] = [dict(r) for r in arows]
            return rec
        finally:
            conn.close()


def list_inspections(limit=100):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM inspections ORDER BY created_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [_row_to_dict(r) for r in rows]
        finally:
            conn.close()


def get_stats():
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_inspections,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_inspections,
                    COALESCE(SUM(pothole_count), 0) AS total_potholes,
                    COALESCE(SUM(longitudinal_count), 0) AS total_longitudinal,
                    COALESCE(SUM(transverse_count), 0) AS total_transverse,
                    COALESCE(SUM(alligator_count), 0) AS total_alligator,
                    SUM(CASE WHEN authority_status = 'Dispatched' THEN 1 ELSE 0 END) AS dispatched_count,
                    SUM(CASE WHEN authority_status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_count
                FROM inspections
                """
            ).fetchone()
            return dict(row) if row else {}
        finally:
            conn.close()


def add_authority_update(inspection_id, status, assignee="", note=""):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("SELECT id FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if not cur:
                return False
            conn.execute(
                """
                UPDATE inspections
                SET authority_status = ?, authority_assignee = ?, authority_notes = ?,
                    current_step = CASE WHEN current_step < 10 THEN 10 ELSE current_step END,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, assignee, note, now, inspection_id),
            )
            conn.execute(
                """
                INSERT INTO authority_logs (inspection_id, status, assignee, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (inspection_id, status, assignee, note, now),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def delete_inspection(inspection_id):
    rec = get_inspection(inspection_id, include_detections=False)
    if not rec:
        return None
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM inspections WHERE id = ?", (inspection_id,))
            conn.commit()
        finally:
            conn.close()
    return rec


# ── AREA OFFICIALS DIRECTORY ──────────────────────────────────────────────────
def list_officials():
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM officials ORDER BY is_default DESC, area_keyword ASC, id ASC"
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_default"] = bool(d.get("is_default", 0))
                out.append(d)
            return out
        finally:
            conn.close()


def add_official(area_keyword, name, department, email, cc_emails="", is_default=False):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            if is_default:
                conn.execute("UPDATE officials SET is_default = 0")
            cur = conn.execute(
                """
                INSERT INTO officials (area_keyword, name, department, email, cc_emails, is_default, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    area_keyword.strip(),
                    name.strip(),
                    department.strip() or "Road Maintenance Department",
                    email.strip(),
                    cc_emails.strip(),
                    1 if is_default else 0,
                    now,
                ),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def delete_official(official_id):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM officials WHERE id = ?", (int(official_id),))
            conn.commit()
        finally:
            conn.close()


def match_officials_for_inspection(inspection):
    """Match respective area officials by checking road_name + location against area_keyword."""
    haystack = f"{inspection.get('road_name', '')} {inspection.get('location', '')} {inspection.get('notes', '')}".lower()
    officials = list_officials()
    matched = []
    for off in officials:
        kw_raw = (off.get("area_keyword") or "").strip().lower()
        if not kw_raw or off.get("is_default"):
            continue
        # Support comma-separated keywords per official entry
        kws = [k.strip() for k in kw_raw.split(",") if k.strip()]
        if any(k in haystack for k in kws):
            matched.append(off)
    if not matched:
        defaults = [o for o in officials if o.get("is_default")]
        if defaults:
            matched = defaults
    return matched


# ── APP SETTINGS (SMTP config, etc.) ──────────────────────────────────────────
def get_settings(prefix=None):
    with _LOCK:
        conn = _connect()
        try:
            if prefix:
                rows = conn.execute(
                    "SELECT key, value FROM app_settings WHERE key LIKE ?", (f"{prefix}%",)
                ).fetchall()
            else:
                rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            return {r["key"]: r["value"] for r in rows}
        finally:
            conn.close()


def set_settings(mapping):
    with _LOCK:
        conn = _connect()
        try:
            for k, v in mapping.items():
                conn.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(k), str(v)),
                )
            conn.commit()
        finally:
            conn.close()


# ── EMAIL DISPATCH LOGS ───────────────────────────────────────────────────────
def add_email_log(inspection_id, recipients, cc, subject, mode, status, error="", eml_path=""):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO email_logs (
                    inspection_id, recipients, cc, subject, mode, status, error, eml_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inspection_id,
                    recipients,
                    cc,
                    subject,
                    mode,
                    status,
                    error,
                    eml_path,
                    now,
                ),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_email_log_by_id(log_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM email_logs WHERE id = ?", (int(log_id),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_email_logs(inspection_id=None, limit=50):
    with _LOCK:
        conn = _connect()
        try:
            if inspection_id:
                rows = conn.execute(
                    "SELECT * FROM email_logs WHERE inspection_id = ? ORDER BY id DESC LIMIT ?",
                    (inspection_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM email_logs ORDER BY id DESC LIMIT ?", (int(limit),)
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# ── USERS, SESSIONS & ACTIVITY AUDIT (RBAC) ───────────────────────────────────
def count_users():
    with _LOCK:
        conn = _connect()
        try:
            return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        finally:
            conn.close()


def create_user(name, email, password_hash, role="user", department="", area_keyword="",
                phone="", district="", mandal="", village=""):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    name, email, password_hash, role, department, area_keyword,
                    phone, district, mandal, village, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    name.strip(), email.strip().lower(), password_hash, role,
                    department.strip(), area_keyword.strip(),
                    phone.strip(), district.strip(), mandal.strip(), village.strip(), now,
                ),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_user_by_email(email):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_user_by_id(user_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_users():
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, name, email, role, phone, department, area_keyword, district, mandal, village, is_active, created_at, last_login_at "
                "FROM users ORDER BY CASE role WHEN 'admin' THEN 1 WHEN 'official' THEN 2 ELSE 3 END, id ASC"
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_active"] = bool(d.get("is_active", 1))
                out.append(d)
            return out
        finally:
            conn.close()


def update_user(user_id, **fields):
    if not fields:
        return
    invalid = set(fields.keys()) - _USER_COLUMNS
    if invalid:
        raise ValueError(f"Invalid user column(s): {', '.join(sorted(invalid))}")
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [int(user_id)]
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(f"UPDATE users SET {cols} WHERE id = ?", vals)
            conn.commit()
        finally:
            conn.close()


def delete_user(user_id):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM users WHERE id = ?", (int(user_id),))
            conn.commit()
        finally:
            conn.close()


def touch_user_login(user_id):
    update_user(user_id, last_login_at=_now())


def create_session(token, user_id, expires_at):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (token, int(user_id), expires_at, _now()),
            )
            conn.commit()
        finally:
            conn.close()


def get_session_with_user(token):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT u.*, s.expires_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def delete_session(token):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
        finally:
            conn.close()


def delete_user_sessions(user_id):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (int(user_id),))
            conn.commit()
        finally:
            conn.close()


def purge_expired_sessions():
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (_now(),))
            conn.commit()
        finally:
            conn.close()


def add_activity(user, action, target="", details="", ip_address=""):
    now = _now()
    uid = user.get("id") if user else None
    uname = user.get("name", "System") if user else "System"
    urole = user.get("role", "system") if user else "system"
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO activity_logs (user_id, user_name, user_role, action, target, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, uname, urole, action, str(target), str(details), now),
            )
            conn.execute(
                """
                INSERT INTO audit_logs (user_id, user_name, user_role, action, target, details, ip_address, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, uname, urole, action, str(target), str(details), str(ip_address or ""), now),
            )
            conn.commit()
        finally:
            conn.close()


def list_activity_logs(limit=120):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_admin_overview():
    with _LOCK:
        conn = _connect()
        try:
            u_counts = {
                r["role"]: r["cnt"]
                for r in conn.execute("SELECT role, COUNT(*) AS cnt FROM users GROUP BY role").fetchall()
            }
            active_sessions = int(
                conn.execute(
                    "SELECT COUNT(*) FROM sessions WHERE expires_at >= ?", (_now(),)
                ).fetchone()[0]
            )
            emails_sent = int(
                conn.execute("SELECT COUNT(*) FROM email_logs WHERE status = 'Sent'").fetchone()[0]
            )
            emails_failed = int(
                conn.execute("SELECT COUNT(*) FROM email_logs WHERE status = 'Failed'").fetchone()[0]
            )
            return {
                "users_by_role": u_counts,
                "total_users": sum(u_counts.values()),
                "active_sessions": active_sessions,
                "emails_sent": emails_sent,
                "emails_failed": emails_failed,
            }
        finally:
            conn.close()



# ── PASSWORD RESET TOKENS ─────────────────────────────────────────────────────
def create_reset_token(user_id, token_hash, expires_at, request_ip="", initiated_by="self"):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, request_ip, initiated_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (int(user_id), token_hash, expires_at, str(request_ip or ""), str(initiated_by or "self"), _now()),
            )
            conn.commit()
        finally:
            conn.close()


def invalidate_user_reset_tokens(user_id):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND (used_at IS NULL OR used_at = '')",
                (now, int(user_id)),
            )
            conn.commit()
        finally:
            conn.close()


def get_reset_token_with_user(token_hash):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT t.id AS token_id, t.user_id, t.token_hash, t.expires_at, t.used_at, t.initiated_by,
                       u.name, u.email, u.role, u.password_hash, u.is_active
                FROM password_reset_tokens t
                JOIN users u ON u.id = t.user_id
                WHERE t.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def mark_reset_token_used(token_hash):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE password_reset_tokens SET used_at = ? WHERE token_hash = ?",
                (_now(), token_hash),
            )
            conn.commit()
        finally:
            conn.close()


def delete_user_sessions_except(user_id, keep_token_hash):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token != ?",
                (int(user_id), keep_token_hash or ""),
            )
            conn.commit()
        finally:
            conn.close()


# ── SESSION MANAGEMENT (ADMIN) ────────────────────────────────────────────────
def list_active_sessions():
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT substr(s.token, 1, 12) AS session_ref, s.user_id, s.expires_at, s.created_at,
                       u.name, u.email, u.role, u.is_active
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.expires_at >= ?
                ORDER BY s.created_at DESC
                """,
                (now,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def revoke_session_by_ref(session_ref):
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "DELETE FROM sessions WHERE substr(token, 1, 12) = ?",
                (str(session_ref or ""),),
            )
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()


# ── COMPLAINTS ────────────────────────────────────────────────────────────────
_COMPLAINT_COLUMNS = {
    "title", "description", "damage_category", "road_name", "district",
    "mandal", "village", "location", "latitude", "longitude",
    "severity", "status", "rating", "feedback", "reopen_reason", "inspection_id",
}


def create_complaint(data):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO complaints (
                    id, inspection_id, citizen_id, title, description, damage_category,
                    road_name, district, mandal, village, location, latitude, longitude,
                    severity, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["id"], data.get("inspection_id"), int(data["citizen_id"]),
                    data.get("title", ""), data.get("description", ""), data.get("damage_category", ""),
                    data.get("road_name", ""), data.get("district", ""), data.get("mandal", ""),
                    data.get("village", ""), data.get("location", ""),
                    data.get("latitude"), data.get("longitude"),
                    data.get("severity", "Low"), data.get("status", "Submitted"),
                    now, now,
                ),
            )
            conn.commit()
            return data["id"]
        finally:
            conn.close()


def get_complaint(complaint_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT c.*, u.name AS citizen_name, u.email AS citizen_email,
                       i.pothole_count, i.longitudinal_count, i.transverse_count, i.alligator_count,
                       i.filename, i.verification_status, i.authority_status, i.status AS ai_status
                FROM complaints c
                LEFT JOIN users u ON u.id = c.citizen_id
                LEFT JOIN inspections i ON i.id = c.inspection_id
                WHERE c.id = ?
                """,
                (complaint_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_complaint_by_inspection(inspection_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM complaints WHERE inspection_id = ? LIMIT 1", (inspection_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_complaints(limit=200):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT c.*, u.name AS citizen_name, u.email AS citizen_email,
                       i.pothole_count, i.longitudinal_count, i.transverse_count, i.alligator_count,
                       i.filename, i.verification_status, i.authority_status, i.status AS ai_status
                FROM complaints c
                LEFT JOIN users u ON u.id = c.citizen_id
                LEFT JOIN inspections i ON i.id = c.inspection_id
                ORDER BY c.created_at DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_complaint(complaint_id, **fields):
    if not fields:
        return
    invalid = set(fields.keys()) - _COMPLAINT_COLUMNS
    if invalid:
        raise ValueError(f"Invalid complaint column(s): {', '.join(sorted(invalid))}")
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [complaint_id]
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(f"UPDATE complaints SET {cols} WHERE id = ?", vals)
            conn.commit()
        finally:
            conn.close()


def sync_complaint_by_inspection(inspection_id, **fields):
    comp = get_complaint_by_inspection(inspection_id)
    if comp:
        update_complaint(comp["id"], **fields)
    return comp


# ── MAINTENANCE TEAMS ─────────────────────────────────────────────────────────
def list_maintenance_teams():
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM maintenance_teams ORDER BY is_active DESC, name ASC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_active"] = bool(d.get("is_active", 1))
                out.append(d)
            return out
        finally:
            conn.close()


def create_maintenance_team(name, department="PWD", contact_email="", contact_phone="", district="", mandal=""):
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO maintenance_teams (name, department, contact_email, contact_phone, district, mandal, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (name.strip(), department.strip() or "PWD", contact_email.strip(),
                 contact_phone.strip(), district.strip(), mandal.strip(), _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def delete_maintenance_team(team_id):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM maintenance_teams WHERE id = ?", (int(team_id),))
            conn.commit()
        finally:
            conn.close()


# ── WORK ORDERS ───────────────────────────────────────────────────────────────
_WORK_ORDER_COLUMNS = {
    "damage_type", "road_location", "district", "mandal", "village",
    "severity", "team_id", "assigned_team", "department",
    "priority", "deadline", "instructions", "status", "rework_reason",
}


def create_work_order(data):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO work_orders (
                    id, inspection_id, complaint_id, damage_type, road_location,
                    district, mandal, village, severity, team_id, assigned_team,
                    department, priority, deadline, instructions, status, created_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["id"], data["inspection_id"], data.get("complaint_id"),
                    data.get("damage_type", ""), data.get("road_location", ""),
                    data.get("district", ""), data.get("mandal", ""), data.get("village", ""),
                    data.get("severity", "Low"), data.get("team_id"),
                    data.get("assigned_team", ""), data.get("department", ""),
                    data.get("priority", "Medium"), data.get("deadline", ""),
                    data.get("instructions", ""), data.get("status", "Pending"),
                    data.get("created_by"), now, now,
                ),
            )
            conn.commit()
            return data["id"]
        finally:
            conn.close()


def get_work_order(wo_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT w.*, i.road_name, i.filename, i.location, i.latitude, i.longitude,
                       i.original_preview_path, i.annotated_preview_path, i.created_by AS inspection_owner
                FROM work_orders w
                LEFT JOIN inspections i ON i.id = w.inspection_id
                WHERE w.id = ?
                """,
                (wo_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            evs = conn.execute(
                "SELECT * FROM repair_evidence WHERE work_order_id = ? ORDER BY id DESC",
                (wo_id,),
            ).fetchall()
            d["evidence"] = [dict(e) for e in evs]
            return d
        finally:
            conn.close()


def list_work_orders(limit=200):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT w.*, i.road_name, i.filename, i.location, i.latitude, i.longitude,
                       i.created_by AS inspection_owner,
                       (SELECT COUNT(*) FROM repair_evidence e WHERE e.work_order_id = w.id) AS evidence_count
                FROM work_orders w
                LEFT JOIN inspections i ON i.id = w.inspection_id
                ORDER BY w.created_at DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_work_order(wo_id, **fields):
    if not fields:
        return
    invalid = set(fields.keys()) - _WORK_ORDER_COLUMNS
    if invalid:
        raise ValueError(f"Invalid work order column(s): {', '.join(sorted(invalid))}")
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [wo_id]
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(f"UPDATE work_orders SET {cols} WHERE id = ?", vals)
            conn.commit()
        finally:
            conn.close()


# ── REPAIR EVIDENCE ───────────────────────────────────────────────────────────
def add_repair_evidence(data):
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO repair_evidence (
                    work_order_id, inspection_id, file_path, filename, media_type,
                    notes, review_status, uploaded_by, uploaded_by_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?)
                """,
                (
                    data["work_order_id"], data["inspection_id"], data["file_path"],
                    data["filename"], data.get("media_type", "image"),
                    data.get("notes", ""), data.get("uploaded_by"),
                    data.get("uploaded_by_name", ""), _now(),
                ),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def get_repair_evidence(evidence_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM repair_evidence WHERE id = ?", (int(evidence_id),)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def list_evidence_for_inspection(inspection_id):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM repair_evidence WHERE inspection_id = ? ORDER BY id DESC",
                (inspection_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_evidence_review(evidence_id, review_status, review_remarks, reviewer_id):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE repair_evidence
                SET review_status = ?, review_remarks = ?, reviewed_by = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (review_status, review_remarks, reviewer_id, _now(), int(evidence_id)),
            )
            conn.commit()
        finally:
            conn.close()


# ── NOTIFICATIONS ─────────────────────────────────────────────────────────────
def add_notification(user_id, title, message, notif_type="info", related_id=""):
    if not user_id:
        return None
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                """
                INSERT INTO notifications (user_id, title, message, type, related_id, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (int(user_id), str(title), str(message), str(notif_type), str(related_id or ""), _now()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def list_notifications(user_id, limit=50):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (int(user_id), int(limit)),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_read"] = bool(d.get("is_read", 0))
                out.append(d)
            return out
        finally:
            conn.close()


def mark_notifications_read(user_id, notification_id=None):
    with _LOCK:
        conn = _connect()
        try:
            if notification_id is not None:
                conn.execute(
                    "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
                    (int(notification_id), int(user_id)),
                )
            else:
                conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (int(user_id),))
            conn.commit()
        finally:
            conn.close()


def list_audit_logs(limit=150):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
            if rows:
                return [dict(r) for r in rows]
            return [dict(r) for r in conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()]
        finally:
            conn.close()


# ── ANALYTICS & DB HEALTH / BACKUP ────────────────────────────────────────────
def get_analytics(inspections_subset=None, work_orders_subset=None):
    insps = inspections_subset if inspections_subset is not None else list_inspections(1000)
    wos = work_orders_subset if work_orders_subset is not None else list_work_orders(1000)

    by_severity = {}
    by_area = {}
    by_status = {}
    by_ai_status = {}
    inference_times = []
    damage_totals = {"pothole": 0, "longitudinal": 0, "transverse": 0, "alligator": 0}

    for r in insps:
        sev = r.get("severity") or "Low"
        by_severity[sev] = by_severity.get(sev, 0) + 1
        area = r.get("district") or r.get("location") or r.get("road_name") or "Unspecified"
        by_area[area] = by_area.get(area, 0) + 1
        ast = r.get("authority_status") or "Pending Review"
        by_status[ast] = by_status.get(ast, 0) + 1
        st = r.get("status") or "queued"
        by_ai_status[st] = by_ai_status.get(st, 0) + 1
        ms = float(r.get("inference_ms") or 0)
        if ms > 0:
            inference_times.append(ms)
        damage_totals["pothole"] += int(r.get("pothole_count") or 0)
        damage_totals["longitudinal"] += int(r.get("longitudinal_count") or 0)
        damage_totals["transverse"] += int(r.get("transverse_count") or 0)
        damage_totals["alligator"] += int(r.get("alligator_count") or 0)

    wo_by_status = {}
    overdue = 0
    today = datetime.date.today().isoformat()
    for w in wos:
        ws = w.get("status") or "Pending"
        wo_by_status[ws] = wo_by_status.get(ws, 0) + 1
        dl = (w.get("deadline") or "").strip()
        if dl and dl < today and ws not in ("Completed", "Verified"):
            overdue += 1

    return {
        "total_inspections": len(insps),
        "by_severity": by_severity,
        "by_area": by_area,
        "by_authority_status": by_status,
        "by_ai_status": by_ai_status,
        "damage_totals": damage_totals,
        "avg_inference_ms": round(sum(inference_times) / len(inference_times), 1) if inference_times else 0.0,
        "max_inference_ms": round(max(inference_times), 1) if inference_times else 0.0,
        "total_work_orders": len(wos),
        "work_orders_by_status": wo_by_status,
        "overdue_work_orders": overdue,
    }


def get_db_health():
    with _LOCK:
        conn = _connect()
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            jmode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            size_bytes = os.path.getsize(DB_PATH) if os.path.isfile(DB_PATH) else 0
            tables = {}
            for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                tables[name] = int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            return {
                "path": DB_PATH,
                "integrity": integrity,
                "journal_mode": jmode,
                "size_kb": round(size_bytes / 1024, 1),
                "table_counts": tables,
            }
        finally:
            conn.close()


def create_db_backup():
    backup_dir = os.path.join(BASE_DIR, "data", "backups")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(backup_dir, f"road_damage_backup_{ts}.db")
    with _LOCK:
        src = _connect()
        dst = sqlite3.connect(out_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    return out_path
