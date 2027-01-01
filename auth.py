import hashlib
import hmac
import secrets
import datetime
import re
from urllib.parse import urlparse

import database as db

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SESSION_COOKIE = "rd_session"
SESSION_DAYS = 7
RESET_TOKEN_MINUTES = 30
VALID_ROLES = ("user", "official", "admin")

_COMMON_WEAK_PASSWORDS = {
    "password1234", "password123!", "123456789012", "qwerty123456",
    "admin1234567", "welcome12345", "letmein12345", "roaddamage12",
    "password@123", "admin@123456",
}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256$120000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_s, salt_hex, hash_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iters_s))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def validate_email(email: str) -> str:
    em = (email or "").strip().lower()
    if not _EMAIL_RE.match(em) or len(em) > 254:
        raise ValueError("Please enter a valid email address.")
    return em


def validate_password(password: str, strict: bool = True) -> str:
    """Validate password complexity.
    strict=True enforces >= 12 chars with upper, lower, digit, and special character."""
    if not password:
        raise ValueError("Password is required.")
    if not strict:
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters long.")
        return password
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long.")
    if password.lower() in _COMMON_WEAK_PASSWORDS:
        raise ValueError("This password is too common. Please choose a stronger password.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain at least one number.")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        raise ValueError("Password must contain at least one special character (e.g. !@#$%^&*).")
    return password


def public_user(row: dict) -> dict | None:
    if not row:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "phone": row.get("phone", "") or "",
        "department": row.get("department", "") or "",
        "area_keyword": row.get("area_keyword", "") or "",
        "district": row.get("district", "") or "",
        "mandal": row.get("mandal", "") or "",
        "village": row.get("village", "") or "",
        "is_active": bool(row.get("is_active", 1)),
        "created_at": row.get("created_at", "") or "",
        "last_login_at": row.get("last_login_at", "") or "",
    }


def seed_default_accounts():
    """Seed initial demo accounts only when the users table is empty."""
    if db.count_users() > 0:
        return []
    defaults = [
        ("System Administrator", "admin@roaddamage.local", "Admin@123", "admin", "System Administration", ""),
        ("Road Maintenance Officer", "official@roaddamage.local", "Official@123", "official", "Public Works Department (PWD)", ""),
        ("Citizen Inspector", "user@roaddamage.local", "User@123", "user", "Public / Citizen", ""),
    ]
    created = []
    for name, em, pwd, role, dept, area in defaults:
        db.create_user(name, em, hash_password(pwd), role, dept, area)
        created.append((role, em))
    return created


def create_session_token(user_id: int) -> tuple[str, str]:
    db.purge_expired_sessions()
    token = secrets.token_urlsafe(32)
    expires = (datetime.datetime.now() + datetime.timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    db.create_session(hash_token(token), user_id, expires)
    return token, expires


def create_password_reset_token(user_id: int, request_ip: str = "", initiated_by: str = "self") -> tuple[str, str]:
    """Generate a single-use CSPRNG reset token, store only its SHA-256 hash,
    and invalidate all prior unused reset tokens for the account."""
    db.invalidate_user_reset_tokens(user_id)
    raw_token = secrets.token_urlsafe(32)
    expires = (datetime.datetime.now() + datetime.timedelta(minutes=RESET_TOKEN_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
    db.create_reset_token(user_id, hash_token(raw_token), expires, request_ip=request_ip, initiated_by=initiated_by)
    return raw_token, expires


def verify_reset_token(raw_token: str) -> dict | None:
    if not raw_token or len(raw_token) < 20:
        return None
    row = db.get_reset_token_with_user(hash_token(raw_token))
    if not row:
        return None
    if row.get("used_at"):
        return None
    if not row.get("is_active", 1):
        return None
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if row.get("expires_at", "") < now:
        return None
    return row


def extract_request_token(headers) -> tuple[str | None, str]:
    """Return (token, source) where source is 'cookie', 'bearer', or ''."""
    cookie_hdr = headers.get("Cookie", "")
    if cookie_hdr:
        for chunk in cookie_hdr.split(";"):
            part = chunk.strip()
            if part.startswith(SESSION_COOKIE + "="):
                val = part[len(SESSION_COOKIE) + 1 :].strip()
                if val:
                    return val, "cookie"
    auth_hdr = headers.get("Authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        val = auth_hdr[7:].strip()
        if val:
            return val, "bearer"
    return None, ""


def get_session_user(headers) -> dict | None:
    token, _ = extract_request_token(headers)
    if not token:
        return None
    token_h = hash_token(token)
    row = db.get_session_with_user(token_h)
    matched_key = token_h
    if not row:
        # Backward compatibility for pre-migration raw tokens
        row = db.get_session_with_user(token)
        matched_key = token
    if not row:
        return None
    if not row.get("is_active", 1):
        return None
    exp = row.get("expires_at", "")
    if exp and exp < datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"):
        db.delete_session(matched_key)
        return None
    u = public_user(row)
    u["_token"] = matched_key
    return u


def _official_has_global_scope(user: dict) -> bool:
    kw_raw = (user.get("area_keyword") or "").strip().lower()
    dist = (user.get("district") or "").strip().lower()
    mand = (user.get("mandal") or "").strip().lower()
    vill = (user.get("village") or "").strip().lower()
    if kw_raw in ("all", "default"):
        return True
    return not (kw_raw or dist or mand or vill)


def has_official_jurisdiction(user: dict, record: dict) -> bool:
    """Strict server-side jurisdiction check for officials using district, mandal, village, and area_keyword."""
    if not user or not record:
        return False
    role = user.get("role")
    if role == "admin":
        return True
    if role != "official":
        return False
    if _official_has_global_scope(user):
        return True
    if record.get("created_by") == user.get("id"):
        return True

    u_dist = (user.get("district") or "").strip().lower()
    u_mand = (user.get("mandal") or "").strip().lower()
    u_vill = (user.get("village") or "").strip().lower()

    r_dist = (record.get("district") or "").strip().lower()
    r_mand = (record.get("mandal") or "").strip().lower()
    r_vill = (record.get("village") or "").strip().lower()
    hay = " ".join([
        str(record.get("road_name", "")),
        str(record.get("road_location", "")),
        str(record.get("location", "")),
        str(record.get("notes", "")),
        str(record.get("description", "")),
        r_dist, r_mand, r_vill,
    ]).lower()

    if u_dist or u_mand or u_vill:
        if u_dist and (u_dist == r_dist or (not r_dist and u_dist in hay)):
            if u_mand and not (u_mand == r_mand or (not r_mand and u_mand in hay)):
                return False
            if u_vill and not (u_vill == r_vill or (not r_vill and u_vill in hay)):
                return False
            return True
        if u_mand and not u_dist and (u_mand == r_mand or (not r_mand and u_mand in hay)):
            if u_vill and not (u_vill == r_vill or (not r_vill and u_vill in hay)):
                return False
            return True
        if u_vill and not u_dist and not u_mand and (u_vill == r_vill or (not r_vill and u_vill in hay)):
            return True

    kw_raw = (user.get("area_keyword") or "").strip().lower()
    if kw_raw:
        kws = [k.strip() for k in kw_raw.split(",") if k.strip()]
        if any(k in hay for k in kws):
            return True
    return False


def is_owner(user: dict, record: dict, owner_field: str = "created_by") -> bool:
    if not user or not record:
        return False
    return record.get(owner_field) == user.get("id")


def can_view_inspection(user: dict, inspection: dict) -> bool:
    if not user or not inspection:
        return False
    role = user.get("role")
    if role == "admin":
        return True
    if role == "official":
        return has_official_jurisdiction(user, inspection)
    return is_owner(user, inspection, "created_by")


def can_view_complaint(user: dict, complaint: dict) -> bool:
    if not user or not complaint:
        return False
    role = user.get("role")
    if role == "admin":
        return True
    if role == "official":
        return has_official_jurisdiction(user, complaint)
    return is_owner(user, complaint, "citizen_id")


def can_view_work_order(user: dict, work_order: dict) -> bool:
    if not user or not work_order:
        return False
    role = user.get("role")
    if role == "admin":
        return True
    if role == "official":
        return has_official_jurisdiction(user, work_order)
    return False


def parse_cookie_token(headers) -> str | None:
    cookie_hdr = headers.get("Cookie", "")
    for chunk in cookie_hdr.split(";"):
        part = chunk.strip()
        if part.startswith(SESSION_COOKIE + "="):
            return part[len(SESSION_COOKIE) + 1 :].strip()
    return None


def is_same_origin_request(headers) -> bool:
    """Defense-in-depth CSRF check for cookie-authenticated mutating requests."""
    host = (headers.get("Host") or "").strip().lower()
    origin = (headers.get("Origin") or "").strip()
    referer = (headers.get("Referer") or "").strip()
    if origin:
        if origin.lower() == "null":
            return False
        return urlparse(origin).netloc.lower() == host
    if referer:
        return urlparse(referer).netloc.lower() == host
    return True
