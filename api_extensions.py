import os
import re
import time
import uuid
import math
import threading
import datetime
from urllib.parse import parse_qs

import auth
import database as db
import email_service

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
EVIDENCE_DIR = os.path.join(DATA_DIR, "evidence")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
os.makedirs(EVIDENCE_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

ALLOWED_EVIDENCE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".mp4", ".mov", ".webm"}
MAX_EVIDENCE_BYTES = 50 * 1024 * 1024  # 50 MB

VALID_WORK_ORDER_STATUSES = (
    "Pending",
    "Assigned",
    "In Progress",
    "Completed",
    "Verified",
    "Rejected / Rework Required",
)
VALID_VERIFICATION_STATUSES = ("Pending Review", "Approved", "Rejected")

# ── PASSWORD RESET RATE LIMITER ───────────────────────────────────────────────
_RESET_LOCK = threading.Lock()
_RESET_BY_KEY = {}  # (ip, email) -> [timestamps]
_RESET_BY_IP = {}   # ip -> [timestamps]
_RESET_WINDOW_SEC = 900  # 15 minutes
_RESET_MAX_PER_KEY = 5
_RESET_MAX_PER_IP = 15


def check_reset_rate_limit(ip, email):
    now = time.time()
    k = (ip or "", (email or "").lower())
    with _RESET_LOCK:
        rk = [t for t in _RESET_BY_KEY.get(k, []) if now - t < _RESET_WINDOW_SEC]
        ri = [t for t in _RESET_BY_IP.get(ip or "", []) if now - t < _RESET_WINDOW_SEC]
        if len(rk) >= _RESET_MAX_PER_KEY or len(ri) >= _RESET_MAX_PER_IP:
            return False
        rk.append(now)
        ri.append(now)
        _RESET_BY_KEY[k] = rk
        _RESET_BY_IP[ip or ""] = ri
        return True


def parse_lat_lon(location_str="", lat_raw="", lon_raw=""):
    """Extract numeric (lat, lon) from explicit fields or a free-text GPS string."""
    def _clean(val):
        try:
            f = float(str(val).strip())
            return f if math.isfinite(f) else None
        except Exception:
            return None

    lat = _clean(lat_raw)
    lon = _clean(lon_raw)
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon

    txt = str(location_str or "").strip()
    if not txt:
        return None, None
    # Match e.g. "17.3850° N, 78.4867° E" or "17.1446 N 79.6001 S" or "17.385, 78.486"
    m = re.search(
        r"(-?\d{1,2}\.\d+)\s*°?\s*([NnSs])?\s*[,\s]+\s*(-?\d{1,3}\.\d+)\s*°?\s*([EeWw])?",
        txt,
    )
    if not m:
        return None, None
    try:
        la = float(m.group(1))
        lo = float(m.group(3))
        if m.group(2) and m.group(2).upper() == "S":
            la = -abs(la)
        if m.group(4) and m.group(4).upper() == "W":
            lo = -abs(lo)
        if -90 <= la <= 90 and -180 <= lo <= 180:
            return round(la, 6), round(lo, 6)
    except Exception:
        pass
    return None, None


def safe_filename(name):
    base = os.path.basename(name or "file")
    return re.sub(r"[^A-Za-z0-9._ ()-]", "_", base).strip() or "file"


def is_within_dir(base_dir, target_path):
    try:
        base_abs = os.path.abspath(base_dir)
        targ_abs = os.path.abspath(target_path)
        return os.path.commonpath([base_abs, targ_abs]) == base_abs
    except ValueError:
        return False


def notify_matching_officials(record, title, message, notif_type="info", related_id=""):
    for u in db.list_users():
        if u["role"] in ("official", "admin") and u.get("is_active"):
            if u["role"] == "admin" or auth.has_official_jurisdiction(u, record):
                db.add_notification(u["id"], title, message, notif_type, related_id)


def _client_ip(handler):
    return handler.client_address[0] if handler.client_address else ""


def _issue_and_send_reset(user_row, ip, initiated_by="self"):
    raw_token, expires_at = auth.create_password_reset_token(
        user_row["id"], request_ip=ip, initiated_by=initiated_by
    )
    base_url = email_service.get_app_base_url()
    reset_url = f"{base_url}/?reset_token={raw_token}"
    email_service.send_password_reset_email(
        user_row["email"],
        user_row.get("name") or "",
        reset_url,
        expires_minutes=auth.RESET_TOKEN_MINUTES,
        initiated_by=initiated_by,
    )
    return expires_at


def _map_authority_to_complaint(auth_status):
    return {
        "Pending Review": "Official Review",
        "Dispatched": "Maintenance Assigned",
        "Scheduled": "Maintenance Assigned",
        "In Repair": "In Progress",
        "Resolved": "Resolved",
    }.get(auth_status, "Official Review")


# ── GET DISPATCH ──────────────────────────────────────────────────────────────
def handle_get(handler, path, parsed):
    if path == "/api/auth/reset-password/validate":
        qs = parse_qs(parsed.query)
        raw_tok = (qs.get("token", [""])[0] or "").strip()
        row = auth.verify_reset_token(raw_tok)
        if not row:
            handler._send_json({"valid": False, "error": "This password reset link is invalid or has expired."}, 400)
            return True
        handler._send_json({"valid": True, "expires_at": row["expires_at"]})
        return True

    if path == "/api/profile":
        user = handler._require_auth()
        if not user:
            return True
        clean = {k: v for k, v in user.items() if k != "_token"}
        handler._send_json({"user": clean})
        return True

    if path == "/api/notifications":
        user = handler._require_auth()
        if not user:
            return True
        items = db.list_notifications(user["id"], 60)
        unread = sum(1 for n in items if not n["is_read"])
        handler._send_json({"notifications": items, "unread_count": unread})
        return True

    if path == "/api/complaints":
        user = handler._require_auth()
        if not user:
            return True
        rows = [c for c in db.list_complaints(300) if auth.can_view_complaint(user, c)]
        # Citizens never see internal fields of other users (already filtered above)
        handler._send_json({"complaints": rows})
        return True

    m_comp = re.fullmatch(r"/api/complaints/([A-Za-z0-9-]+)", path)
    if m_comp:
        user = handler._require_auth()
        if not user:
            return True
        comp = db.get_complaint(m_comp.group(1))
        if not comp:
            handler._send_json({"error": "Complaint not found."}, 404)
            return True
        if not auth.can_view_complaint(user, comp):
            handler._send_json({"error": "Access denied to this complaint."}, 403)
            return True
        if comp.get("inspection_id"):
            comp["evidence"] = db.list_evidence_for_inspection(comp["inspection_id"])
        handler._send_json({"complaint": comp})
        return True

    if path == "/api/maintenance-teams":
        if not handler._require_auth(("official", "admin")):
            return True
        handler._send_json({"teams": db.list_maintenance_teams()})
        return True

    if path == "/api/work-orders":
        user = handler._require_auth(("official", "admin"))
        if not user:
            return True
        rows = [w for w in db.list_work_orders(300) if auth.can_view_work_order(user, w)]
        handler._send_json({"work_orders": rows})
        return True

    m_wo = re.fullmatch(r"/api/work-orders/([A-Za-z0-9-]+)", path)
    if m_wo:
        user = handler._require_auth(("official", "admin"))
        if not user:
            return True
        wo = db.get_work_order(m_wo.group(1))
        if not wo:
            handler._send_json({"error": "Work order not found."}, 404)
            return True
        if not auth.can_view_work_order(user, wo):
            handler._send_json({"error": "Access denied to this jurisdiction's work order."}, 403)
            return True
        handler._send_json({"work_order": wo})
        return True

    m_iev = re.fullmatch(r"/api/inspections/([a-f0-9-]+)/evidence", path)
    if m_iev:
        user = handler._require_auth()
        if not user:
            return True
        rec = db.get_inspection(m_iev.group(1), include_detections=False)
        if not rec:
            handler._send_json({"error": "Inspection not found."}, 404)
            return True
        if not auth.can_view_inspection(user, rec):
            handler._send_json({"error": "Access denied."}, 403)
            return True
        evs = db.list_evidence_for_inspection(rec["id"])
        if user["role"] == "user":
            evs = [e for e in evs if e.get("review_status") == "Approved"]
        handler._send_json({"evidence": evs})
        return True

    m_ev_file = re.fullmatch(r"/api/evidence/(\d+)", path)
    if m_ev_file:
        user = handler._require_auth()
        if not user:
            return True
        ev = db.get_repair_evidence(int(m_ev_file.group(1)))
        if not ev or not ev.get("file_path"):
            handler._send_json({"error": "Evidence file not found."}, 404)
            return True
        rec = db.get_inspection(ev["inspection_id"], include_detections=False)
        if not rec or not auth.can_view_inspection(user, rec):
            handler._send_json({"error": "Access denied."}, 403)
            return True
        if user["role"] == "user" and ev.get("review_status") != "Approved":
            handler._send_json({"error": "Evidence not yet approved for public view."}, 403)
            return True
        fp = ev["file_path"]
        if not is_within_dir(EVIDENCE_DIR, fp):
            handler._send_json({"error": "Forbidden"}, 403)
            return True
        handler._send_file(fp)
        return True

    if path == "/api/map/damages":
        user = handler._require_auth()
        if not user:
            return True
        qs = parse_qs(parsed.query)
        sev_f = (qs.get("severity", [""])[0] or "").strip().lower()
        dtype_f = (qs.get("damage_type", [""])[0] or "").strip().lower()
        area_f = (qs.get("area", [""])[0] or "").strip().lower()

        points = []
        for rec in db.list_inspections(500):
            if not auth.can_view_inspection(user, rec):
                continue
            lat, lon = rec.get("latitude"), rec.get("longitude")
            if lat is None or lon is None:
                lat, lon = parse_lat_lon(rec.get("location", ""))
            if sev_f and (rec.get("severity") or "").lower() != sev_f:
                continue
            if area_f:
                hay = f"{rec.get('district','')} {rec.get('mandal','')} {rec.get('village','')} {rec.get('location','')} {rec.get('road_name','')}".lower()
                if area_f not in hay:
                    continue
            if dtype_f:
                col_map = {
                    "pothole": "pothole_count",
                    "longitudinal": "longitudinal_count",
                    "transverse": "transverse_count",
                    "alligator": "alligator_count",
                }
                if dtype_f in col_map and int(rec.get(col_map[dtype_f]) or 0) <= 0:
                    continue
            points.append({
                "id": rec["id"],
                "road_name": rec.get("road_name") or rec.get("filename"),
                "location": rec.get("location") or "",
                "district": rec.get("district") or "",
                "mandal": rec.get("mandal") or "",
                "village": rec.get("village") or "",
                "latitude": lat,
                "longitude": lon,
                "severity": rec.get("severity") or "Low",
                "verification_status": rec.get("verification_status") or "Pending Review",
                "authority_status": rec.get("authority_status") or "Pending Review",
                "pothole_count": int(rec.get("pothole_count") or 0),
                "longitudinal_count": int(rec.get("longitudinal_count") or 0),
                "transverse_count": int(rec.get("transverse_count") or 0),
                "alligator_count": int(rec.get("alligator_count") or 0),
                "created_at": rec.get("created_at") or "",
            })
        handler._send_json({"points": points})
        return True

    if path == "/api/analytics":
        user = handler._require_auth(("official", "admin"))
        if not user:
            return True
        insps = [x for x in db.list_inspections(1000) if auth.can_view_inspection(user, x)]
        wos = [w for w in db.list_work_orders(1000) if auth.can_view_work_order(user, w)]
        comps = [c for c in db.list_complaints(1000) if auth.can_view_complaint(user, c)]
        analytics = db.get_analytics(insps, wos)
        analytics["total_complaints"] = len(comps)
        analytics["verified_inspections"] = sum(
            1 for x in insps if x.get("verification_status") == "Approved"
        )
        analytics["pending_verification"] = sum(
            1 for x in insps if (x.get("verification_status") or "Pending Review") == "Pending Review"
        )
        analytics["high_severity_count"] = sum(
            1 for x in insps if x.get("severity") in ("High", "Critical")
        )
        analytics["ai_models"] = {
            "semantic_segmentation": "LRASPP-MobileNetV3-Large (384px)",
            "object_detection": "YOLOv8n-seg (448px) + OpenCV Distress Localizer",
        }
        handler._send_json(analytics)
        return True

    if path == "/api/audit-logs":
        user = handler._require_auth(("official", "admin"))
        if not user:
            return True
        logs = db.list_audit_logs(200)
        if user["role"] == "official":
            visible_ids = {x["id"][:8] for x in db.list_inspections(500) if auth.can_view_inspection(user, x)}
            full_ids = {x["id"] for x in db.list_inspections(500) if auth.can_view_inspection(user, x)}
            logs = [
                l for l in logs
                if l.get("user_id") == user["id"]
                or (l.get("target") in visible_ids)
                or (l.get("target") in full_ids)
            ]
        handler._send_json({"logs": logs})
        return True

    if path == "/api/admin/sessions":
        if not handler._require_auth(("admin",)):
            return True
        handler._send_json({"sessions": db.list_active_sessions()})
        return True

    if path == "/api/admin/db/health":
        if not handler._require_auth(("admin",)):
            return True
        handler._send_json(db.get_db_health())
        return True

    return False


# ── POST DISPATCH ─────────────────────────────────────────────────────────────
def handle_post(handler, path, parsed_multipart_multi):
    ip = _client_ip(handler)

    if path == "/api/auth/forgot-password":
        generic_msg = (
            "If an account exists with that email address, a secure password reset link "
            "has been sent. The link expires in 30 minutes."
        )
        try:
            body = handler._read_json()
            raw_email = (body.get("email") or "").strip().lower()
            if not raw_email or "@" not in raw_email:
                handler._send_json({"error": "Please enter a valid email address."}, 400)
                return True
            if not check_reset_rate_limit(ip, raw_email):
                handler._send_json({"error": "Too many password reset requests. Please try again in 15 minutes."}, 429)
                return True

            row = db.get_user_by_email(raw_email)
            if row and row.get("is_active", 1):
                cfg = email_service.get_smtp_config(include_secret=False)
                if not cfg.get("configured"):
                    db.add_activity(None, "password_reset_smtp_missing", raw_email, "SMTP not configured", ip)
                    # Do not expose whether email exists in production, but warn clearly about SMTP config
                    handler._send_json({
                        "ok": False,
                        "error": "Email service (SMTP) is not configured yet. Please contact the system administrator.",
                    }, 503)
                    return True
                try:
                    _issue_and_send_reset(row, ip, initiated_by="self")
                    db.add_activity(
                        {"id": row["id"], "name": row["name"], "role": row["role"]},
                        "password_reset_requested", raw_email, "Reset email dispatched", ip,
                    )
                except Exception as mail_err:
                    db.add_activity(None, "password_reset_email_failed", raw_email, type(mail_err).__name__, ip)
                    handler._send_json({
                        "ok": False,
                        "error": "Unable to send the reset email right now. Please try again later or contact an administrator.",
                    }, 502)
                    return True
            else:
                db.add_activity(None, "password_reset_requested", "unmatched", "Ignored silently (enumeration protection)", ip)

            handler._send_json({"ok": True, "message": generic_msg}, 200)
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/auth/reset-password":
        try:
            body = handler._read_json()
            raw_tok = (body.get("token") or "").strip()
            new_pwd = body.get("new_password") or ""
            confirm_pwd = body.get("confirm_password") or ""

            if not raw_tok:
                handler._send_json({"error": "Missing password reset token."}, 400)
                return True
            tok_row = auth.verify_reset_token(raw_tok)
            if not tok_row:
                handler._send_json({"error": "This password reset link is invalid, expired, or already used."}, 400)
                return True
            if new_pwd != confirm_pwd:
                handler._send_json({"error": "New password and confirmation do not match."}, 400)
                return True
            auth.validate_password(new_pwd, strict=True)
            if auth.verify_password(new_pwd, tok_row.get("password_hash", "")):
                handler._send_json({"error": "New password must be different from your current password."}, 400)
                return True

            db.update_user(tok_row["user_id"], password_hash=auth.hash_password(new_pwd))
            db.mark_reset_token_used(tok_row["token_hash"])
            db.invalidate_user_reset_tokens(tok_row["user_id"])
            db.delete_user_sessions(tok_row["user_id"])
            db.add_activity(
                {"id": tok_row["user_id"], "name": tok_row["name"], "role": tok_row["role"]},
                "password_reset_completed", tok_row["email"], "Password updated and all sessions revoked", ip,
            )
            db.add_notification(
                tok_row["user_id"],
                "Password Reset Successful",
                "Your password was changed via a reset link. All previous sessions have been signed out.",
                "security",
            )
            handler._send_json({"ok": True, "message": "Password reset successful. Please sign in with your new password."})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/profile":
        user = handler._require_auth(check_csrf=True)
        if not user:
            return True
        try:
            body = handler._read_json()
            updates = {}
            if "name" in body:
                nm = str(body["name"] or "").strip()
                if not nm:
                    handler._send_json({"error": "Name cannot be empty."}, 400)
                    return True
                updates["name"] = nm
            for field in ("phone", "district", "mandal", "village"):
                if field in body:
                    # Officials cannot self-modify their jurisdiction assignments
                    if user["role"] == "official" and field in ("district", "mandal", "village"):
                        continue
                    updates[field] = str(body[field] or "").strip()[:120]
            if updates:
                db.update_user(user["id"], **updates)
                db.add_activity(user, "profile_updated", user["email"], f"Fields: {', '.join(updates.keys())}", ip)
            fresh = auth.public_user(db.get_user_by_id(user["id"]))
            handler._send_json({"user": fresh})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/auth/change-password":
        user = handler._require_auth(check_csrf=True)
        if not user:
            return True
        try:
            body = handler._read_json()
            cur_pwd = body.get("current_password") or ""
            new_pwd = body.get("new_password") or ""
            confirm_pwd = body.get("confirm_password") or ""
            row = db.get_user_by_id(user["id"])
            if not row or not auth.verify_password(cur_pwd, row.get("password_hash", "")):
                handler._send_json({"error": "Current password is incorrect."}, 400)
                return True
            if new_pwd != confirm_pwd:
                handler._send_json({"error": "New password and confirmation do not match."}, 400)
                return True
            auth.validate_password(new_pwd, strict=True)
            if auth.verify_password(new_pwd, row.get("password_hash", "")):
                handler._send_json({"error": "New password must be different from your current password."}, 400)
                return True

            db.update_user(user["id"], password_hash=auth.hash_password(new_pwd))
            db.delete_user_sessions_except(user["id"], user.get("_token", ""))
            db.add_activity(user, "password_changed", user["email"], "Changed password while signed in; other sessions revoked", ip)
            db.add_notification(
                user["id"],
                "Password Changed",
                "Your password was updated successfully. All other active sessions have been signed out.",
                "security",
            )
            handler._send_json({"ok": True, "message": "Password changed successfully. Other active sessions were signed out."})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/notifications/read":
        user = handler._require_auth(check_csrf=True)
        if not user:
            return True
        try:
            body = handler._read_json()
            nid = body.get("notification_id")
            db.mark_notifications_read(user["id"], int(nid) if nid is not None else None)
            handler._send_json({"ok": True})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_cfb = re.fullmatch(r"/api/complaints/([A-Za-z0-9-]+)/feedback", path)
    if m_cfb:
        user = handler._require_auth(("user",), check_csrf=True)
        if not user:
            return True
        comp = db.get_complaint(m_cfb.group(1))
        if not comp:
            handler._send_json({"error": "Complaint not found."}, 404)
            return True
        if not auth.is_owner(user, comp, "citizen_id"):
            handler._send_json({"error": "Access denied."}, 403)
            return True
        try:
            body = handler._read_json()
            rating = int(body.get("rating", 0))
            if rating < 1 or rating > 5:
                handler._send_json({"error": "Rating must be between 1 and 5."}, 400)
                return True
            fb = str(body.get("feedback") or "").strip()[:1000]
            db.update_complaint(comp["id"], rating=rating, feedback=fb)
            db.add_activity(user, "complaint_feedback", comp["id"], f"Rating: {rating}/5", ip)
            handler._send_json({"complaint": db.get_complaint(comp["id"])})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_creopen = re.fullmatch(r"/api/complaints/([A-Za-z0-9-]+)/reopen", path)
    if m_creopen:
        user = handler._require_auth(("user",), check_csrf=True)
        if not user:
            return True
        comp = db.get_complaint(m_creopen.group(1))
        if not comp:
            handler._send_json({"error": "Complaint not found."}, 404)
            return True
        if not auth.is_owner(user, comp, "citizen_id"):
            handler._send_json({"error": "Access denied."}, 403)
            return True
        try:
            body = handler._read_json()
            reason = str(body.get("reason") or "").strip()[:1000]
            if not reason:
                handler._send_json({"error": "Please explain why you are reopening this complaint."}, 400)
                return True
            db.update_complaint(comp["id"], status="Official Review", reopen_reason=reason)
            if comp.get("inspection_id"):
                db.add_authority_update(comp["inspection_id"], "Pending Review", "", f"Citizen reopened complaint: {reason}")
                db.update_inspection(comp["inspection_id"], verification_status="Pending Review")
            notify_matching_officials(
                comp,
                "Complaint Reopened",
                f"{comp['id']} ({comp.get('road_name') or 'Road'}) was reopened by citizen: {reason}",
                "warning",
                comp["id"],
            )
            db.add_activity(user, "complaint_reopened", comp["id"], reason[:200], ip)
            handler._send_json({"complaint": db.get_complaint(comp["id"])})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_verify = re.fullmatch(r"/api/inspections/([a-f0-9-]+)/verify", path)
    if m_verify:
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        insp_id = m_verify.group(1)
        rec = db.get_inspection(insp_id, include_detections=False)
        if not rec:
            handler._send_json({"error": "Inspection not found."}, 404)
            return True
        if not auth.can_view_inspection(user, rec):
            handler._send_json({"error": "Access denied for this jurisdiction."}, 403)
            return True
        try:
            body = handler._read_json()
            vstat = (body.get("verification_status") or "").strip()
            if vstat not in VALID_VERIFICATION_STATUSES:
                handler._send_json({"error": "Invalid verification status."}, 400)
                return True
            remarks = str(body.get("verification_remarks") or "").strip()[:1000]
            if vstat == "Rejected" and not remarks:
                handler._send_json({"error": "Please provide remarks explaining why detections were rejected."}, 400)
                return True
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            db.update_inspection(
                insp_id,
                verification_status=vstat,
                verification_remarks=remarks,
                verified_by=user["id"],
                verified_by_name=user["name"],
                verified_at=now_str,
            )
            db.add_authority_update(insp_id, rec.get("authority_status") or "Pending Review", user["name"], f"AI Verification: {vstat}. {remarks}".strip())
            c_status = "Approved" if vstat == "Approved" else "Official Review"
            comp = db.sync_complaint_by_inspection(insp_id, status=c_status)
            if rec.get("created_by"):
                db.add_notification(
                    rec["created_by"],
                    f"Inspection {vstat}",
                    f"Official reviewed {rec.get('road_name') or rec['filename']}: {vstat}. {remarks}".strip(),
                    "success" if vstat == "Approved" else "warning",
                    comp["id"] if comp else insp_id,
                )
            db.add_activity(user, "inspection_verified", insp_id[:8], f"{vstat}: {remarks[:120]}", ip)
            updated = db.get_inspection(insp_id, include_detections=True)
            updated["matched_officials"] = db.match_officials_for_inspection(updated)
            handler._send_json(updated)
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/maintenance-teams":
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        try:
            body = handler._read_json()
            name = (body.get("name") or "").strip()
            if not name:
                handler._send_json({"error": "Team name is required."}, 400)
                return True
            tid = db.create_maintenance_team(
                name,
                body.get("department") or "PWD",
                body.get("contact_email") or "",
                body.get("contact_phone") or "",
                body.get("district") or "",
                body.get("mandal") or "",
            )
            db.add_activity(user, "team_created", name, body.get("department") or "PWD", ip)
            handler._send_json({"id": tid, "teams": db.list_maintenance_teams()}, 201)
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    if path == "/api/work-orders":
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        try:
            body = handler._read_json()
            insp_id = (body.get("inspection_id") or "").strip()
            rec = db.get_inspection(insp_id, include_detections=False)
            if not rec:
                handler._send_json({"error": "Inspection not found."}, 404)
                return True
            if not auth.can_view_inspection(user, rec):
                handler._send_json({"error": "Access denied for this jurisdiction."}, 403)
                return True
            assigned_team = (body.get("assigned_team") or "").strip()
            team_id = body.get("team_id")
            if team_id:
                team_id = int(team_id)
                tmatch = next((t for t in db.list_maintenance_teams() if t["id"] == team_id), None)
                if tmatch and not assigned_team:
                    assigned_team = tmatch["name"]
            else:
                team_id = None
            comp = db.get_complaint_by_inspection(insp_id)
            wo_id = f"WO-{str(uuid.uuid4())[:8].upper()}"
            init_status = "Assigned" if assigned_team else "Pending"
            db.create_work_order({
                "id": wo_id,
                "inspection_id": insp_id,
                "complaint_id": comp["id"] if comp else None,
                "damage_type": (body.get("damage_type") or rec.get("damage_category") or "Road Damage").strip(),
                "road_location": (body.get("road_location") or rec.get("road_name") or rec.get("location") or "").strip(),
                "district": rec.get("district") or "",
                "mandal": rec.get("mandal") or "",
                "village": rec.get("village") or "",
                "severity": (body.get("severity") or rec.get("severity") or "Low").strip(),
                "team_id": team_id,
                "assigned_team": assigned_team,
                "department": (body.get("department") or user.get("department") or "PWD").strip(),
                "priority": (body.get("priority") or ("Critical" if rec.get("severity") == "Critical" else "High" if rec.get("severity") == "High" else "Medium")).strip(),
                "deadline": (body.get("deadline") or "").strip(),
                "instructions": (body.get("instructions") or "").strip()[:1500],
                "status": init_status,
                "created_by": user["id"],
            })
            db.add_authority_update(insp_id, "Dispatched" if assigned_team else "Scheduled", assigned_team, f"Work order {wo_id} created ({init_status}).")
            if comp:
                db.update_complaint(comp["id"], status="Maintenance Assigned")
            if rec.get("created_by"):
                db.add_notification(
                    rec["created_by"],
                    "Maintenance Work Order Created",
                    f"Work order {wo_id} created for {rec.get('road_name') or rec['filename']}" + (f" (Team: {assigned_team})" if assigned_team else ""),
                    "info",
                    wo_id,
                )
            db.add_activity(user, "work_order_created", wo_id, f"insp={insp_id[:8]} team={assigned_team or 'unassigned'}", ip)
            handler._send_json({"work_order": db.get_work_order(wo_id)}, 201)
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_wost = re.fullmatch(r"/api/work-orders/([A-Za-z0-9-]+)/status", path)
    if m_wost:
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        wo_id = m_wost.group(1)
        wo = db.get_work_order(wo_id)
        if not wo:
            handler._send_json({"error": "Work order not found."}, 404)
            return True
        if not auth.can_view_work_order(user, wo):
            handler._send_json({"error": "Access denied for this jurisdiction."}, 403)
            return True
        try:
            body = handler._read_json()
            new_status = (body.get("status") or "").strip()
            if new_status not in VALID_WORK_ORDER_STATUSES:
                handler._send_json({"error": "Invalid work order status."}, 400)
                return True
            rework_reason = (body.get("rework_reason") or "").strip()[:1000]
            if new_status == "Rejected / Rework Required" and not rework_reason:
                handler._send_json({"error": "Provide a reason when requesting rework."}, 400)
                return True
            updates = {"status": new_status}
            if rework_reason:
                updates["rework_reason"] = rework_reason
            if "assigned_team" in body:
                updates["assigned_team"] = str(body["assigned_team"] or "").strip()
            if "deadline" in body:
                updates["deadline"] = str(body["deadline"] or "").strip()
            if "priority" in body:
                updates["priority"] = str(body["priority"] or "").strip()
            db.update_work_order(wo_id, **updates)

            # Sync inspection & complaint timeline
            insp_status_map = {
                "Pending": "Pending Review",
                "Assigned": "Dispatched",
                "In Progress": "In Repair",
                "Completed": "In Repair",
                "Verified": "Resolved",
                "Rejected / Rework Required": "In Repair",
            }
            comp_status_map = {
                "Pending": "Approved",
                "Assigned": "Maintenance Assigned",
                "In Progress": "In Progress",
                "Completed": "Repair Completed",
                "Verified": "Resolved",
                "Rejected / Rework Required": "In Progress",
            }
            db.add_authority_update(
                wo["inspection_id"],
                insp_status_map[new_status],
                updates.get("assigned_team", wo.get("assigned_team", "")),
                f"Work Order {wo_id} -> {new_status}" + (f": {rework_reason}" if rework_reason else ""),
            )
            db.sync_complaint_by_inspection(wo["inspection_id"], status=comp_status_map[new_status])
            if wo.get("inspection_owner"):
                db.add_notification(
                    wo["inspection_owner"],
                    f"Repair Update: {new_status}",
                    f"Work order {wo_id} is now '{new_status}'." + (f" Note: {rework_reason}" if rework_reason else ""),
                    "success" if new_status == "Verified" else "info",
                    wo_id,
                )
            db.add_activity(user, "work_order_status", wo_id, new_status, ip)
            handler._send_json({"work_order": db.get_work_order(wo_id)})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_evup = re.fullmatch(r"/api/work-orders/([A-Za-z0-9-]+)/evidence", path)
    if m_evup:
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        wo_id = m_evup.group(1)
        wo = db.get_work_order(wo_id)
        if not wo:
            handler._send_json({"error": "Work order not found."}, 404)
            return True
        if not auth.can_view_work_order(user, wo):
            handler._send_json({"error": "Access denied for this jurisdiction."}, 403)
            return True
        try:
            ctype = handler.headers.get("Content-Type", "")
            clen = int(handler.headers.get("Content-Length", "0"))
            if clen <= 0 or clen > MAX_EVIDENCE_BYTES:
                handler._send_json({"error": "Invalid evidence file size (max 50 MB)."}, 400)
                return True
            fields, file_list = parsed_multipart_multi(handler.rfile, ctype, clen)
            if not file_list:
                handler._send_json({"error": "No evidence file uploaded."}, 400)
                return True
            _, raw_fn, _, data = file_list[0]
            fn = safe_filename(raw_fn)
            ext = os.path.splitext(fn)[1].lower()
            if ext not in ALLOWED_EVIDENCE_EXTS:
                handler._send_json({"error": f"Unsupported evidence file type: {ext}"}, 400)
                return True
            save_name = f"{wo_id}_{uuid.uuid4().hex[:8]}{ext}"
            save_path = os.path.join(EVIDENCE_DIR, save_name)
            with open(save_path, "wb") as f:
                f.write(data)
            media_type = "video" if ext in {".mp4", ".mov", ".webm"} else "image"
            eid = db.add_repair_evidence({
                "work_order_id": wo_id,
                "inspection_id": wo["inspection_id"],
                "file_path": save_path,
                "filename": fn,
                "media_type": media_type,
                "notes": (fields.get("notes") or "").strip()[:1000],
                "uploaded_by": user["id"],
                "uploaded_by_name": user["name"],
            })
            db.add_activity(user, "repair_evidence_uploaded", wo_id, fn, ip)
            handler._send_json({"id": eid, "work_order": db.get_work_order(wo_id)}, 201)
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_evrev = re.fullmatch(r"/api/evidence/(\d+)/review", path)
    if m_evrev:
        user = handler._require_auth(("official", "admin"), check_csrf=True)
        if not user:
            return True
        eid = int(m_evrev.group(1))
        ev = db.get_repair_evidence(eid)
        if not ev:
            handler._send_json({"error": "Evidence not found."}, 404)
            return True
        wo = db.get_work_order(ev["work_order_id"])
        if not wo or not auth.can_view_work_order(user, wo):
            handler._send_json({"error": "Access denied for this jurisdiction."}, 403)
            return True
        try:
            body = handler._read_json()
            rstat = (body.get("review_status") or "").strip()
            if rstat not in ("Approved", "Rejected"):
                handler._send_json({"error": "review_status must be Approved or Rejected."}, 400)
                return True
            remarks = str(body.get("review_remarks") or "").strip()[:1000]
            if rstat == "Rejected" and not remarks:
                handler._send_json({"error": "Provide a reason when rejecting repair evidence."}, 400)
                return True
            db.update_evidence_review(eid, rstat, remarks, user["id"])
            if rstat == "Approved":
                db.update_work_order(wo["id"], status="Verified")
                db.add_authority_update(wo["inspection_id"], "Resolved", user["name"], f"Repair evidence approved. {remarks}".strip())
                db.sync_complaint_by_inspection(wo["inspection_id"], status="Resolved")
                if wo.get("inspection_owner"):
                    db.add_notification(
                        wo["inspection_owner"],
                        "Road Repair Verified & Resolved",
                        f"Your road damage complaint for {wo.get('road_name') or wo['id']} has been repaired and officially verified.",
                        "success",
                        wo["id"],
                    )
            else:
                db.update_work_order(wo["id"], status="Rejected / Rework Required", rework_reason=remarks)
                db.add_authority_update(wo["inspection_id"], "In Repair", user["name"], f"Repair evidence rejected: {remarks}")
                db.sync_complaint_by_inspection(wo["inspection_id"], status="In Progress")
            db.add_activity(user, "evidence_reviewed", f"EV#{eid}", f"{rstat} ({wo['id']})", ip)
            handler._send_json({"work_order": db.get_work_order(wo["id"])})
        except Exception as e:
            handler._send_json({"error": str(e)}, 400)
        return True

    m_init_reset = re.fullmatch(r"/api/admin/users/(\d+)/initiate-reset", path)
    if m_init_reset:
        admin_user = handler._require_auth(("admin",), check_csrf=True)
        if not admin_user:
            return True
        target = db.get_user_by_id(int(m_init_reset.group(1)))
        if not target:
            handler._send_json({"error": "User not found."}, 404)
            return True
        cfg = email_service.get_smtp_config(include_secret=False)
        if not cfg.get("configured"):
            handler._send_json({
                "error": "SMTP is not configured. Configure SMTP settings before initiating email password recovery.",
            }, 503)
            return True
        try:
            _issue_and_send_reset(target, ip, initiated_by="admin")
            db.add_activity(admin_user, "admin_password_reset_sent", target["email"], "Sent secure single-use reset link", ip)
            handler._send_json({"ok": True, "message": f"Secure password reset link sent to {target['email']}."})
        except Exception as e:
            db.add_activity(admin_user, "admin_password_reset_failed", target["email"], type(e).__name__, ip)
            handler._send_json({"error": f"Failed to send reset email: {e}"}, 502)
        return True

    if path == "/api/admin/db/backup":
        admin_user = handler._require_auth(("admin",), check_csrf=True)
        if not admin_user:
            return True
        try:
            out_path = db.create_db_backup()
            db.add_activity(admin_user, "db_backup_created", os.path.basename(out_path), "Hot SQLite backup completed", ip)
            handler._send_json({"ok": True, "filename": os.path.basename(out_path), "health": db.get_db_health()})
        except Exception as e:
            handler._send_json({"error": str(e)}, 500)
        return True

    return False


# ── DELETE DISPATCH ───────────────────────────────────────────────────────────
def handle_delete(handler, path):
    ip = _client_ip(handler)
    m_sess = re.fullmatch(r"/api/admin/sessions/([a-f0-9]+)", path)
    if m_sess:
        admin_user = handler._require_auth(("admin",), check_csrf=True)
        if not admin_user:
            return True
        ref = m_sess.group(1)
        removed = db.revoke_session_by_ref(ref)
        db.add_activity(admin_user, "session_revoked", ref, f"Removed {removed} session(s)", ip)
        handler._send_json({"ok": True, "revoked": removed, "sessions": db.list_active_sessions()})
        return True

    m_team = re.fullmatch(r"/api/maintenance-teams/(\d+)", path)
    if m_team:
        admin_user = handler._require_auth(("admin",), check_csrf=True)
        if not admin_user:
            return True
        db.delete_maintenance_team(int(m_team.group(1)))
        db.add_activity(admin_user, "team_deleted", m_team.group(1), "Removed maintenance team", ip)
        handler._send_json({"deleted": int(m_team.group(1)), "teams": db.list_maintenance_teams()})
        return True

    return False
