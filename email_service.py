import os
import re
import ssl
import html
import smtplib
import datetime
from email.message import EmailMessage
from email.utils import formataddr

import database as db

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

_PLACEHOLDER_MARKERS = (
    "your-gmail@gmail.com",
    "paste-your-16-char-app-password-here",
    "official-email@example.com",
)


def _is_placeholder(val):
    v = (val or "").strip().lower()
    return (not v) or any(p in v for p in _PLACEHOLDER_MARKERS)


def load_env_file(env_path=None):
    """Read key=value pairs from .env without requiring python-dotenv."""
    path = env_path or _ENV_PATH
    values = {}
    if not os.path.isfile(path):
        return values
    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            key = k.strip()
            val = v.strip().strip('"').strip("'")
            if key:
                values[key] = val
    return values


def sync_env_officials(env_path=None):
    """Sync OFFICIAL_EMAIL and AREA_OFFICIALS from .env into SQLite officials directory."""
    env = load_env_file(env_path)
    existing = db.list_officials()
    existing_emails = {(o["area_keyword"].strip().lower(), o["email"].strip().lower()) for o in existing}
    added = 0

    def_email = env.get("OFFICIAL_EMAIL", "").strip()
    if def_email and not _is_placeholder(def_email):
        try:
            valid = parse_email_list(def_email)
            if valid:
                key = ("default", ", ".join(valid).lower())
                if key not in existing_emails:
                    db.add_official(
                        "Default",
                        env.get("OFFICIAL_NAME", "Executive Engineer - Road Maintenance"),
                        env.get("OFFICIAL_DEPT", "Public Works Department (PWD)"),
                        ", ".join(valid),
                        env.get("OFFICIAL_CC", ""),
                        is_default=True,
                    )
                    existing_emails.add(key)
                    added += 1
        except ValueError:
            pass

    area_raw = env.get("AREA_OFFICIALS", "").strip()
    if area_raw:
        for entry in area_raw.split(";"):
            parts = [p.strip() for p in entry.split("|")]
            if len(parts) < 4:
                continue
            area_kw, name, dept, em = parts[0], parts[1], parts[2], parts[3]
            cc = parts[4] if len(parts) >= 5 else ""
            if not area_kw or _is_placeholder(em):
                continue
            try:
                valid = parse_email_list(em)
                if not valid:
                    continue
                key = (area_kw.lower(), ", ".join(valid).lower())
                if key not in existing_emails:
                    db.add_official(area_kw, name or area_kw, dept or "Road Maintenance Department",
                                    ", ".join(valid), cc, is_default=False)
                    existing_emails.add(key)
                    added += 1
            except ValueError:
                continue
    return added


SMTP_DEFAULTS = {
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_security": "starttls",  # starttls | ssl | none
    "smtp_user": "",
    "smtp_pass": "",
    "smtp_from_name": "Drone-Based Automated Road Damage Detection and Classification",
    "smtp_from_email": "",
    "smtp_auto_send": "0",
}

PRESETS = {
    "gmail": {"smtp_host": "smtp.gmail.com", "smtp_port": "587", "smtp_security": "starttls"},
    "outlook": {"smtp_host": "smtp.office365.com", "smtp_port": "587", "smtp_security": "starttls"},
    "zoho": {"smtp_host": "smtp.zoho.com", "smtp_port": "587", "smtp_security": "starttls"},
    "yahoo": {"smtp_host": "smtp.mail.yahoo.com", "smtp_port": "465", "smtp_security": "ssl"},
}


def get_smtp_config(include_secret=False):
    stored = db.get_settings("smtp_")
    dotenv = load_env_file()
    cfg = {}
    for k, default in SMTP_DEFAULTS.items():
        env_key = k.upper()
        # Priority: non-placeholder .env value / OS env -> SQLite UI setting -> default
        file_val = dotenv.get(env_key, "")
        os_val = os.environ.get(env_key, "")
        db_val = stored.get(k, "")
        if file_val and not _is_placeholder(file_val):
            val = file_val
        elif os_val and not _is_placeholder(os_val):
            val = os_val
        elif db_val and not _is_placeholder(db_val):
            val = db_val
        else:
            val = default
        cfg[k] = val
    # If user only fills SMTP_USER, reuse it as SMTP_FROM_EMAIL automatically
    if not cfg["smtp_from_email"] and cfg["smtp_user"]:
        cfg["smtp_from_email"] = cfg["smtp_user"]
    # Strip spaces in Gmail App Passwords if pasted like "abcd efgh ijkl mnop"
    if "gmail" in cfg["smtp_host"].lower() and cfg["smtp_pass"]:
        cfg["smtp_pass"] = cfg["smtp_pass"].replace(" ", "")
    cfg["smtp_port"] = int(cfg["smtp_port"] or 587)
    cfg["smtp_auto_send"] = str(cfg["smtp_auto_send"]).lower() in ("1", "true", "yes", "on")
    cfg["has_password"] = bool(cfg["smtp_pass"])
    cfg["env_file_exists"] = os.path.isfile(_ENV_PATH)
    cfg["configured"] = bool(cfg["smtp_host"] and (cfg["smtp_from_email"] or cfg["smtp_user"]) and cfg["smtp_pass"])
    if not include_secret:
        cfg.pop("smtp_pass", None)
    return cfg


def save_smtp_config(payload):
    to_save = {}
    for k in ("smtp_host", "smtp_port", "smtp_security", "smtp_user", "smtp_from_name", "smtp_from_email"):
        if k in payload:
            to_save[k] = str(payload[k]).strip()
    if "smtp_pass" in payload and str(payload["smtp_pass"]).strip() != "":
        to_save["smtp_pass"] = str(payload["smtp_pass"])
    if payload.get("clear_password"):
        to_save["smtp_pass"] = ""
    if "smtp_auto_send" in payload:
        to_save["smtp_auto_send"] = "1" if payload["smtp_auto_send"] else "0"
    if to_save:
        db.set_settings(to_save)
    return get_smtp_config(include_secret=False)


def parse_email_list(raw):
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        items = raw
    else:
        items = re.split(r"[,;\n]+", str(raw))
    cleaned = []
    seen = set()
    for item in items:
        addr = item.strip()
        if not addr:
            continue
        if not _EMAIL_RE.match(addr):
            raise ValueError(f"Invalid email address: {addr}")
        if addr.lower() not in seen:
            seen.add(addr.lower())
            cleaned.append(addr)
    return cleaned


def default_subject(inspection, template_type="report"):
    sev = (inspection.get("severity") or "Low").upper()
    road = inspection.get("road_name") or inspection.get("filename") or "Road Segment"
    loc = inspection.get("location") or ""
    loc_part = f" ({loc})" if loc else ""
    if template_type == "resolved":
        return f"[RESOLVED] Road Damage Complaint Closed — {road}{loc_part}"
    if template_type == "custom":
        return f"Road Maintenance Update — {road}{loc_part}"
    return f"[{sev} PRIORITY] Road Damage Inspection Report — {road}{loc_part}"


def build_resolved_html(inspection, official_note="", inline_cid="annotated_preview", has_inline_img=False, extra_names=None):
    esc = html.escape
    road = inspection.get("road_name") or inspection.get("filename") or "Road Segment"
    loc = inspection.get("location") or "Not specified"
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ph = int(inspection.get("pothole_count", 0))
    lc = int(inspection.get("longitudinal_count", 0))
    tc = int(inspection.get("transverse_count", 0))
    ac = int(inspection.get("alligator_count", 0))
    team = inspection.get("authority_assignee") or "Road Maintenance Team"

    note_block = ""
    if (official_note or "").strip():
        note_block = f"""
        <div style="margin-top:16px;padding:12px 14px;background:#ecfdf5;border-left:4px solid #16a34a;border-radius:0 6px 6px 0;font-size:13px;color:#14532d;line-height:1.5;">
          <strong>Resolution Details / Official Remarks:</strong><br/>{esc(official_note.strip()).replace(chr(10), '<br/>')}
        </div>"""

    img_block = ""
    if has_inline_img:
        img_block = f"""
        <div style="margin-top:18px;">
          <h3 style="margin:0 0 8px;font-size:14px;color:#166534;">Original Reported Damage Reference</h3>
          <img src="cid:{inline_cid}" alt="Reported damage" style="width:100%;max-width:640px;height:auto;border:1px solid #bbf7d0;border-radius:6px;display:block;" />
        </div>"""

    att_block = ""
    if extra_names:
        items = "".join(f"<li style='margin:3px 0;'>{esc(n)}</li>" for n in extra_names)
        att_block = f"""
        <div style="margin-top:16px;padding:10px 14px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12.5px;color:#334155;">
          <strong>Attached Resolution Media &amp; Evidence Files:</strong>
          <ul style="margin:6px 0 0;padding-left:18px;">{items}</ul>
        </div>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:'Segoe UI',Arial,Helvetica,sans-serif;color:#0f172a;">
  <table width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr><td align="center">
      <table width="680" cellspacing="0" cellpadding="0" style="max-width:680px;width:100%;background:#ffffff;border:1px solid #bbf7d0;border-radius:10px;overflow:hidden;">
        <tr>
          <td style="background:#166534;padding:20px 24px;color:#ffffff;">
            <table width="100%" cellspacing="0" cellpadding="0">
              <tr>
                <td>
                  <div style="font-size:11px;letter-spacing:1px;color:#dcfce7;font-weight:700;text-transform:uppercase;">Complaint Resolution Notification</div>
                  <div style="font-size:20px;font-weight:700;margin-top:3px;">Road Maintenance Work Completed</div>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:6px 14px;border-radius:16px;background:#16a34a;border:1px solid #bbf7d0;color:#ffffff;font-size:12px;font-weight:700;">
                    RESOLVED
                  </span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:22px 24px;">
            <p style="margin:0 0 12px;font-size:13.5px;color:#334155;">Dear Road Maintenance Authority / Stakeholder,</p>
            <p style="margin:0 0 16px;font-size:13.5px;color:#334155;line-height:1.5;">
              The road damage complaint for <strong>{esc(road)}</strong> has been marked as <strong>Resolved</strong>. Please find the summary, attached inspection reports, and resolution media evidence below.
            </p>
            <table width="100%" cellspacing="0" cellpadding="0" style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12.5px;">
              <tr>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;width:50%;"><strong>Road Segment:</strong> {esc(road)}</td>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;width:50%;"><strong>Inspection ID:</strong> {esc(str(inspection.get('id', ''))[:12])}</td>
              </tr>
              <tr>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;"><strong>Area / Location:</strong> {esc(loc)}</td>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;"><strong>Assigned Team:</strong> {esc(team)}</td>
              </tr>
              <tr>
                <td colspan="2" style="padding:8px 12px;"><strong>Originally Reported Defects:</strong> Potholes: {ph} &bull; Longitudinal: {lc} &bull; Transverse: {tc} &bull; Alligator: {ac}</td>
              </tr>
            </table>
            {note_block}
            {att_block}
            {img_block}
            <p style="margin:20px 0 0;font-size:12.5px;color:#475569;">
              Resolved timestamp: <strong>{esc(now_str)}</strong>. Please contact the maintenance department if further follow-up is required.
            </p>
          </td>
        </tr>
        <tr>
          <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:12px 24px;font-size:11px;color:#64748b;">
            Drone-Based Automated Road Damage Detection and Classification &bull; Complaint Closure Dispatch
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body></html>"""


def build_custom_html(subject, body_text, extra_names=None, inspection=None):
    esc = html.escape
    meta = ""
    if inspection:
        meta = f"""
        <div style="margin-bottom:14px;padding:8px 12px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12px;color:#334155;">
          <strong>Ref Inspection:</strong> {esc(inspection.get('road_name') or inspection.get('filename') or '')}
          (ID: {esc(str(inspection.get('id', ''))[:12])}) &bull; Status: <strong>{esc(inspection.get('authority_status', 'Pending Review'))}</strong>
        </div>"""
    att_block = ""
    if extra_names:
        items = "".join(f"<li style='margin:2px 0;'>{esc(n)}</li>" for n in extra_names)
        att_block = f"""
        <div style="margin-top:16px;padding:10px 14px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12px;color:#334155;">
          <strong>Attached Files:</strong><ul style="margin:6px 0 0;padding-left:18px;">{items}</ul>
        </div>"""
    body_html = esc(body_text or "").replace("\n", "<br/>")
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:'Segoe UI',Arial,Helvetica,sans-serif;color:#0f172a;">
  <table width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr><td align="center">
      <table width="660" cellspacing="0" cellpadding="0" style="max-width:660px;width:100%;background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;">
        <tr>
          <td style="background:#0b3d7a;padding:18px 24px;color:#ffffff;">
            <div style="font-size:11px;letter-spacing:1px;color:#bfdbfe;font-weight:700;text-transform:uppercase;">Road Maintenance Communication</div>
            <div style="font-size:18px;font-weight:700;margin-top:3px;">{esc(subject or 'Road Maintenance Update')}</div>
          </td>
        </tr>
        <tr>
          <td style="padding:22px 24px;font-size:13.5px;color:#1e293b;line-height:1.55;">
            {meta}
            <div>{body_html}</div>
            {att_block}
          </td>
        </tr>
        <tr>
          <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:12px 24px;font-size:11px;color:#64748b;">
            Drone-Based Automated Road Damage Detection and Classification
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body></html>"""


def build_email_html(inspection, detections, official_note="", inline_cid="annotated_preview", has_inline_img=False):
    esc = html.escape
    sev = inspection.get("severity") or "Low"
    sev_bg = {
        "Critical": "#b91c1c",
        "High": "#c2410c",
        "Moderate": "#b45309",
        "Low": "#15803d",
    }.get(sev, "#334155")

    ph = int(inspection.get("pothole_count", 0))
    lc = int(inspection.get("longitudinal_count", 0))
    tc = int(inspection.get("transverse_count", 0))
    ac = int(inspection.get("alligator_count", 0))
    unit_note = (
        f"Calibrated ({inspection['px_per_m']:.2f} px/m — cm/m)"
        if inspection.get("px_per_m")
        else "Uncalibrated (exact pixel units: px / px²)"
    )

    rec_text = {
        "Critical": "Immediate maintenance dispatch recommended: severe potholes or widespread alligator cracking detected. Risk to vehicle safety.",
        "High": "Priority maintenance scheduling recommended within 7 days to arrest structural deterioration.",
        "Moderate": "Routine repair scheduling recommended: monitor crack propagation and schedule localized patching.",
        "Low": "Road surface condition acceptable. Continue scheduled drone inspection monitoring.",
    }.get(sev, "Review attached inspection report for maintenance planning.")

    # Sort most significant detections for the inline snapshot table
    top_dets = sorted(
        detections or [],
        key=lambda d: (0 if d.get("damage_type") == "pothole" else 1 if d.get("damage_type") == "alligator crack" else 2, -float(d.get("area_px", 0))),
    )[:10]

    badge_colors = {
        "pothole": "#d21e1e",
        "longitudinal crack": "#f08214",
        "transverse crack": "#19afeb",
        "alligator crack": "#65a30d",
    }

    rows_html = ""
    for i, d in enumerate(top_dets, start=1):
        dt = d.get("damage_type", "damage")
        bg = badge_colors.get(dt, "#475569")
        row_bg = "#f8fafc" if i % 2 == 0 else "#ffffff"
        rows_html += f"""
        <tr style="background:{row_bg};">
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#334155;">{i}</td>
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#334155;">{esc(str(d.get('frame_idx', 0)))}</td>
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;">
            <span style="display:inline-block;padding:2px 8px;border-radius:10px;background:{bg};color:#ffffff;font-size:11px;font-weight:700;">{esc(dt.title())}</span>
          </td>
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-weight:600;">{esc(str(d.get('size_display', '')))}</td>
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-weight:600;">{esc(str(d.get('length_display', '')))}</td>
          <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#334155;">{esc(str(d.get('area_display', '')))}</td>
        </tr>"""

    det_section = ""
    if rows_html:
        more_note = ""
        if len(detections or []) > len(top_dets):
            more_note = f"<p style='font-size:11px;color:#64748b;margin:8px 0 0;'>Showing top {len(top_dets)} of {len(detections)} detected defects. See attached PDF and CSV files for the complete dataset.</p>"
        det_section = f"""
        <div style="margin-top:20px;">
          <h3 style="margin:0 0 8px;font-size:14px;color:#0b3d7a;">Key Detected Defects &amp; Measurements</h3>
          <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;font-size:12px;border:1px solid #cbd5e1;">
            <thead>
              <tr style="background:#0b3d7a;color:#ffffff;text-align:left;">
                <th style="padding:7px 8px;">#</th>
                <th style="padding:7px 8px;">Frame</th>
                <th style="padding:7px 8px;">Damage Class</th>
                <th style="padding:7px 8px;">BBox Size</th>
                <th style="padding:7px 8px;">Length</th>
                <th style="padding:7px 8px;">Area</th>
              </tr>
            </thead>
            <tbody>{rows_html}</tbody>
          </table>
          {more_note}
        </div>"""

    img_section = ""
    if has_inline_img:
        img_section = f"""
        <div style="margin-top:20px;">
          <h3 style="margin:0 0 8px;font-size:14px;color:#0b3d7a;">Annotated Damage Preview (Peak Frame)</h3>
          <img src="cid:{inline_cid}" alt="Annotated road damage preview" style="width:100%;max-width:640px;height:auto;border:1px solid #cbd5e1;border-radius:6px;display:block;" />
        </div>"""

    note_section = ""
    if official_note.strip():
        note_section = f"""
        <div style="margin-top:16px;padding:10px 14px;background:#eff6ff;border-left:4px solid #1d6fd6;border-radius:0 6px 6px 0;font-size:12.5px;color:#1e3a8a;">
          <strong>Inspector / Dispatch Note:</strong><br/>{esc(official_note.strip()).replace(chr(10), '<br/>')}
        </div>"""

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:'Segoe UI',Arial,Helvetica,sans-serif;color:#0f172a;">
  <table width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr><td align="center">
      <table width="680" cellspacing="0" cellpadding="0" style="max-width:680px;width:100%;background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;">
        <!-- Banner -->
        <tr>
          <td style="background:#0b3d7a;padding:20px 24px;color:#ffffff;">
            <table width="100%" cellspacing="0" cellpadding="0">
              <tr>
                <td>
                  <div style="font-size:11px;letter-spacing:1px;color:#bfdbfe;font-weight:700;text-transform:uppercase;">Automated Drone Inspection Dispatch</div>
                  <div style="font-size:20px;font-weight:700;margin-top:3px;">Road Damage Inspection Report</div>
                </td>
                <td align="right" valign="middle">
                  <span style="display:inline-block;padding:6px 12px;border-radius:16px;background:{sev_bg};color:#ffffff;font-size:12px;font-weight:700;letter-spacing:0.4px;">
                    {esc(sev.upper())} PRIORITY
                  </span>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- Body -->
        <tr>
          <td style="padding:22px 24px;">
            <p style="margin:0 0 14px;font-size:13.5px;color:#334155;">
              Dear Road Maintenance Authority Official,
            </p>
            <p style="margin:0 0 16px;font-size:13.5px;color:#334155;line-height:1.5;">
              Automated drone-based road surface analysis has completed for the segment below. Please find the summary below along with the full <strong>PDF Inspection Report</strong> and <strong>CSV Measurements Data</strong> attached for action and maintenance scheduling.
            </p>

            <!-- Metadata -->
            <table width="100%" cellspacing="0" cellpadding="0" style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12.5px;">
              <tr>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;width:50%;"><strong>Road Segment:</strong> {esc(inspection.get('road_name') or 'Not specified')}</td>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;width:50%;"><strong>Inspection ID:</strong> {esc(str(inspection.get('id', ''))[:12])}</td>
              </tr>
              <tr>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;"><strong>Area / Location:</strong> {esc(inspection.get('location') or 'Not specified')}</td>
                <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;"><strong>Media Source:</strong> {esc(inspection.get('filename', ''))} ({esc(str(inspection.get('media_type', '')).upper())})</td>
              </tr>
              <tr>
                <td style="padding:8px 12px;"><strong>Scale Mode:</strong> {esc(unit_note)}</td>
                <td style="padding:8px 12px;"><strong>Frames Analyzed:</strong> {inspection.get('processed_frames', 0)} / {inspection.get('total_frames', 1)}</td>
              </tr>
            </table>

            <!-- Damage KPI cards -->
            <table width="100%" cellspacing="8" cellpadding="0" style="margin:14px -8px 0;">
              <tr>
                <td width="25%" align="center" style="border:1px solid #d21e1e;border-top:4px solid #d21e1e;border-radius:6px;padding:10px 6px;">
                  <div style="font-size:22px;font-weight:800;color:#0f172a;">{ph}</div>
                  <div style="font-size:11px;font-weight:700;color:#475569;">Pothole</div>
                </td>
                <td width="25%" align="center" style="border:1px solid #f08214;border-top:4px solid #f08214;border-radius:6px;padding:10px 6px;">
                  <div style="font-size:22px;font-weight:800;color:#0f172a;">{lc}</div>
                  <div style="font-size:11px;font-weight:700;color:#475569;">Longitudinal</div>
                </td>
                <td width="25%" align="center" style="border:1px solid #19afeb;border-top:4px solid #19afeb;border-radius:6px;padding:10px 6px;">
                  <div style="font-size:22px;font-weight:800;color:#0f172a;">{tc}</div>
                  <div style="font-size:11px;font-weight:700;color:#475569;">Transverse</div>
                </td>
                <td width="25%" align="center" style="border:1px solid #65a30d;border-top:4px solid #65a30d;border-radius:6px;padding:10px 6px;">
                  <div style="font-size:22px;font-weight:800;color:#0f172a;">{ac}</div>
                  <div style="font-size:11px;font-weight:700;color:#475569;">Alligator</div>
                </td>
              </tr>
            </table>

            <!-- Recommendation -->
            <div style="margin-top:16px;padding:12px 14px;background:#fffbeb;border:1px solid #f59e0b;border-radius:6px;font-size:12.5px;color:#1e293b;">
              <strong style="color:#92400e;">RECOMMENDED ACTION:</strong> {esc(rec_text)}
            </div>

            {note_section}
            {img_section}
            {det_section}

            <p style="margin:22px 0 0;font-size:12.5px;color:#475569;">
              Attachments included: <strong>PDF Inspection Report</strong> &amp; <strong>CSV Measurements Spreadsheet</strong>.<br/>
              Please acknowledge receipt and update the work order status in the Authority Dispatch portal.
            </p>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:12px 24px;font-size:11px;color:#64748b;">
            Drone-Based Automated Road Damage Detection and Classification &bull;
            Generated {esc(now_str)} &bull; Pipeline: CLAHE &rarr; LRASPP-MobileNetV3 &rarr; YOLOv8n-seg + Distress Localizer
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def build_email_text(inspection, detections, official_note=""):
    lines = [
        "ROAD DAMAGE INSPECTION REPORT",
        "==============================",
        f"Severity:     {(inspection.get('severity') or 'Low').upper()} PRIORITY",
        f"Inspection:   {inspection.get('id', '')}",
        f"Road Segment: {inspection.get('road_name') or 'Not specified'}",
        f"Location:     {inspection.get('location') or 'Not specified'}",
        f"Source File:  {inspection.get('filename', '')} ({str(inspection.get('media_type', '')).upper()})",
        f"Scale Mode:   {'Calibrated ' + str(inspection['px_per_m']) + ' px/m' if inspection.get('px_per_m') else 'Uncalibrated (px)'}",
        "",
        "DAMAGE COUNTS:",
        f"  Pothole:            {inspection.get('pothole_count', 0)}",
        f"  Longitudinal Crack: {inspection.get('longitudinal_count', 0)}",
        f"  Transverse Crack:   {inspection.get('transverse_count', 0)}",
        f"  Alligator Crack:    {inspection.get('alligator_count', 0)}",
    ]
    if official_note.strip():
        lines += ["", "DISPATCH NOTE:", f"  {official_note.strip()}"]
    lines += [
        "",
        "Full PDF report and CSV measurements are attached.",
        "Please acknowledge receipt and schedule appropriate maintenance.",
    ]
    return "\n".join(lines)


def _guess_mime(filename):
    import mimetypes
    mt, _ = mimetypes.guess_type(filename or "")
    if mt and "/" in mt:
        return mt.split("/", 1)
    return "application", "octet-stream"


def _create_message(
    sender_name, sender_email, to_list, cc_list, subject,
    inspection=None, detections=None, official_note="",
    template_type="report",
    attach_pdf=True, attach_csv=True, attach_annotated=True, attach_original=False,
    extra_attachments=None,
):
    msg = EmailMessage()
    clean_subj = re.sub(r"[\r\n]+", " ", str(subject or "")).strip()
    msg["From"] = formataddr((sender_name, sender_email)) if sender_name else sender_email
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = clean_subj

    extra_attachments = extra_attachments or []
    extra_names = [fn for fn, _, _ in extra_attachments]

    ann_path = (inspection or {}).get("annotated_preview_path") or ""
    has_img = bool(attach_annotated and ann_path and os.path.isfile(ann_path))
    cid = "annotated_preview"

    if template_type == "custom" or inspection is None:
        plain = official_note.strip() or "Please find the attached road maintenance files."
        if extra_names:
            plain += "\n\nAttachments:\n" + "\n".join(f" - {n}" for n in extra_names)
        msg.set_content(plain)
        html_body = build_custom_html(subject, official_note, extra_names=extra_names, inspection=inspection)
        msg.add_alternative(html_body, subtype="html")
    elif template_type == "resolved":
        plain = (
            f"COMPLAINT RESOLVED — {inspection.get('road_name') or inspection.get('filename')}\n"
            f"Inspection ID: {inspection.get('id', '')}\n"
            f"Location: {inspection.get('location') or 'Not specified'}\n\n"
            f"{official_note.strip() or 'Road maintenance work has been completed and marked as resolved.'}\n"
        )
        msg.set_content(plain)
        html_body = build_resolved_html(
            inspection, official_note, inline_cid=cid, has_inline_img=has_img, extra_names=extra_names
        )
        msg.add_alternative(html_body, subtype="html")
        if has_img:
            with open(ann_path, "rb") as f:
                msg.get_payload()[1].add_related(
                    f.read(), maintype="image", subtype="jpeg", cid=f"<{cid}>", filename="reported_damage_preview.jpg"
                )
    else:
        msg.set_content(build_email_text(inspection, detections or [], official_note))
        html_body = build_email_html(inspection, detections or [], official_note, inline_cid=cid, has_inline_img=has_img)
        msg.add_alternative(html_body, subtype="html")
        if has_img:
            with open(ann_path, "rb") as f:
                msg.get_payload()[1].add_related(
                    f.read(), maintype="image", subtype="jpeg", cid=f"<{cid}>", filename="annotated_preview.jpg"
                )

    if inspection:
        short_id = str(inspection.get("id", "report"))[:8]
        pdf_path = inspection.get("pdf_report_path") or ""
        if attach_pdf and pdf_path and os.path.isfile(pdf_path):
            with open(pdf_path, "rb") as f:
                msg.add_attachment(
                    f.read(), maintype="application", subtype="pdf", filename=f"road_damage_report_{short_id}.pdf"
                )
        csv_path = inspection.get("csv_report_path") or ""
        if attach_csv and csv_path and os.path.isfile(csv_path):
            with open(csv_path, "rb") as f:
                msg.add_attachment(
                    f.read(), maintype="text", subtype="csv", filename=f"road_damage_report_{short_id}.csv"
                )
        orig_path = inspection.get("original_preview_path") or ""
        if attach_original and orig_path and os.path.isfile(orig_path):
            with open(orig_path, "rb") as f:
                msg.add_attachment(
                    f.read(), maintype="image", subtype="jpeg", filename=f"original_input_{short_id}.jpg"
                )

    for fn, data, mt in extra_attachments:
        if mt and "/" in mt:
            main_t, sub_t = mt.split("/", 1)
        else:
            main_t, sub_t = _guess_mime(fn)
        msg.add_attachment(data, maintype=main_t, subtype=sub_t, filename=os.path.basename(fn))
    return msg


def _smtp_send(cfg, msg, all_recipients):
    host = cfg["smtp_host"]
    port = int(cfg["smtp_port"] or 587)
    sec = (cfg.get("smtp_security") or "starttls").lower()
    user = cfg.get("smtp_user") or ""
    pwd = cfg.get("smtp_pass") or ""
    sender = cfg.get("smtp_from_email") or user

    ctx = ssl.create_default_context()
    if sec == "ssl":
        with smtplib.SMTP_SSL(host, port, timeout=25, context=ctx) as server:
            if user and pwd:
                server.login(user, pwd)
            server.send_message(msg, from_addr=sender, to_addrs=all_recipients)
    else:
        with smtplib.SMTP(host, port, timeout=25) as server:
            server.ehlo()
            if sec == "starttls":
                server.starttls(context=ctx)
                server.ehlo()
            if user and pwd:
                server.login(user, pwd)
            server.send_message(msg, from_addr=sender, to_addrs=all_recipients)


def dispatch_report_email(
    inspection, to_raw, cc_raw="", subject=None, note="",
    save_eml_only=False, reports_dir=None,
    template_type="report",
    attach_pdf=True, attach_csv=True, attach_annotated=True, attach_original=False,
    extra_attachments=None, mark_resolved=False,
):
    to_list = parse_email_list(to_raw)
    if not to_list:
        raise ValueError("Please provide at least one recipient email address.")
    cc_list = parse_email_list(cc_raw)
    subj = (subject or "").strip() or (
        default_subject(inspection, template_type) if inspection else "Road Maintenance Communication"
    )
    extra_attachments = extra_attachments or []
    total_extra_bytes = sum(len(b) for _, b, _ in extra_attachments)
    if total_extra_bytes > 20 * 1024 * 1024:
        raise ValueError("Total uploaded attachments exceed 20 MB (Gmail SMTP limit is ~25 MB encoded).")

    cfg = get_smtp_config(include_secret=True)
    sender_email = cfg.get("smtp_from_email") or cfg.get("smtp_user") or "noreply@roaddamage.local"
    sender_name = cfg.get("smtp_from_name") or "Drone-Based Automated Road Damage Detection and Classification"

    msg = _create_message(
        sender_name, sender_email, to_list, cc_list, subj,
        inspection=inspection,
        detections=(inspection or {}).get("detections") or [],
        official_note=note,
        template_type=template_type,
        attach_pdf=attach_pdf,
        attach_csv=attach_csv,
        attach_annotated=attach_annotated,
        attach_original=attach_original,
        extra_attachments=extra_attachments,
    )

    if reports_dir is None:
        reports_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "reports")
    os.makedirs(reports_dir, exist_ok=True)
    prefix = (inspection or {}).get("id") or "compose"
    eml_path = os.path.join(
        reports_dir,
        f"{prefix}_{template_type}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.eml",
    )
    with open(eml_path, "wb") as f:
        f.write(bytes(msg))

    insp_id = (inspection or {}).get("id")
    att_desc = f"{len(extra_attachments)} extra file(s)" if extra_attachments else "standard reports"

    if save_eml_only:
        log_id = db.add_email_log(
            insp_id, ", ".join(to_list), ", ".join(cc_list), subj,
            mode=f"eml_{template_type}", status="Preview Saved", error="", eml_path=eml_path
        )
        return {"ok": True, "mode": "eml_preview", "log_id": log_id, "eml_path": eml_path, "recipients": to_list}

    if not cfg.get("configured"):
        err = "SMTP is not configured yet. Save your SMTP host, email & app password in Settings (or click 'Save .EML Draft')."
        db.add_email_log(
            insp_id, ", ".join(to_list), ", ".join(cc_list), subj,
            mode="smtp", status="Failed", error=err, eml_path=eml_path
        )
        raise RuntimeError(err)

    try:
        all_rcpts = to_list + [c for c in cc_list if c.lower() not in {x.lower() for x in to_list}]
        _smtp_send(cfg, msg, all_rcpts)
        log_id = db.add_email_log(
            insp_id, ", ".join(to_list), ", ".join(cc_list), subj,
            mode=f"smtp_{template_type}", status="Sent", error="", eml_path=eml_path
        )
        if insp_id:
            if mark_resolved or template_type == "resolved":
                db.add_authority_update(
                    insp_id,
                    "Resolved",
                    ", ".join(to_list),
                    f"Complaint resolved & emailed ({att_desc}). Subject: {subj}",
                )
            else:
                db.add_authority_update(
                    insp_id,
                    "Dispatched",
                    ", ".join(to_list),
                    f"Official email dispatched ({att_desc}). Subject: {subj}",
                )
        return {
            "ok": True,
            "mode": "smtp",
            "log_id": log_id,
            "eml_path": eml_path,
            "recipients": to_list,
            "attachments_sent": len(extra_attachments),
        }
    except Exception as e:
        db.add_email_log(
            insp_id, ", ".join(to_list), ", ".join(cc_list), subj,
            mode=f"smtp_{template_type}", status="Failed", error=str(e), eml_path=eml_path
        )
        raise


def send_test_email(recipient_raw):
    to_list = parse_email_list(recipient_raw)
    if not to_list:
        raise ValueError("Enter a valid test recipient email address.")
    cfg = get_smtp_config(include_secret=True)
    if not cfg.get("configured"):
        raise RuntimeError("SMTP is not configured yet. Enter Host, Sender Email, and Password first.")
    sender_email = cfg.get("smtp_from_email") or cfg.get("smtp_user")
    sender_name = cfg.get("smtp_from_name") or "Drone-Based Automated Road Damage Detection and Classification"

    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender_email)) if sender_name else sender_email
    msg["To"] = ", ".join(to_list)
    msg["Subject"] = "SMTP Test — Drone-Based Automated Road Damage Detection and Classification"
    msg.set_content(
        "Your SMTP configuration is working correctly.\n"
        "Automated road damage reports (PDF + CSV + annotated preview) are ready to dispatch to area officials."
    )
    msg.add_alternative(
        """<div style="font-family:Segoe UI,Arial,sans-serif;max-width:540px;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden;">
             <div style="background:#0b3d7a;color:#fff;padding:14px 18px;font-weight:700;font-size:16px;">SMTP Connection Verified</div>
             <div style="padding:16px 18px;color:#1e293b;font-size:13.5px;line-height:1.5;">
               Your <strong>Drone-Based Automated Road Damage Detection and Classification</strong> email service is configured properly.<br/>
               Generated PDF &amp; CSV inspection reports can now be dispatched automatically to respective area officials.
             </div>
           </div>""",
        subtype="html",
    )
    try:
        _smtp_send(cfg, msg, to_list)
        db.add_email_log(None, ", ".join(to_list), "", msg["Subject"], "smtp_test", "Sent")
        return {"ok": True, "recipients": to_list}
    except Exception as e:
        db.add_email_log(None, ", ".join(to_list), "", msg["Subject"], "smtp_test", "Failed", str(e))
        raise


def get_app_base_url():
    """Return trusted configured application base URL for links inside emails."""
    dotenv = load_env_file()
    raw = (dotenv.get("APP_BASE_URL") or os.environ.get("APP_BASE_URL") or "http://127.0.0.1:8000").strip()
    return raw.rstrip("/")


def send_password_reset_email(recipient_email, recipient_name, reset_url, expires_minutes=30, initiated_by="self"):
    """Send a secure password reset email without logging the reset token."""
    to_list = parse_email_list(recipient_email)
    if not to_list:
        raise ValueError("Invalid recipient email.")
    cfg = get_smtp_config(include_secret=True)
    if not cfg.get("configured"):
        raise RuntimeError("SMTP is not configured.")

    esc = html.escape
    sender_email = cfg.get("smtp_from_email") or cfg.get("smtp_user")
    sender_name = cfg.get("smtp_from_name") or "Road Damage Monitoring System"
    subject = "Password Reset Request – Road Damage Monitoring System"
    intro = (
        "An administrator initiated a password reset for your account."
        if initiated_by == "admin"
        else "We received a request to reset your password."
    )

    plain = (
        f"Hello {recipient_name or ''},\n\n"
        f"{intro}\n\n"
        f"Open the secure link below to create a new password:\n"
        f"{reset_url}\n\n"
        f"This link expires after {expires_minutes} minutes and can only be used once.\n\n"
        f"If you did not request this password reset, you can safely ignore this email.\n\n"
        f"Regards,\nRoad Damage Monitoring System"
    )
    html_body = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:'Segoe UI',Arial,sans-serif;color:#0f172a;">
  <table width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr><td align="center">
      <table width="560" cellspacing="0" cellpadding="0" style="max-width:560px;width:100%;background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;">
        <tr>
          <td style="background:#0b3d7a;padding:18px 24px;color:#ffffff;">
            <div style="font-size:11px;letter-spacing:1px;color:#bfdbfe;font-weight:700;text-transform:uppercase;">Account Security</div>
            <div style="font-size:19px;font-weight:700;margin-top:3px;">Password Reset Request</div>
          </td>
        </tr>
        <tr>
          <td style="padding:24px;font-size:14px;color:#334155;line-height:1.6;">
            <p style="margin:0 0 12px;">Hello <strong>{esc(recipient_name or 'User')}</strong>,</p>
            <p style="margin:0 0 18px;">{esc(intro)}</p>
            <p style="margin:0 0 18px;text-align:center;">
              <a href="{esc(reset_url)}" style="display:inline-block;background:#0b3d7a;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 24px;border-radius:8px;">
                Reset My Password
              </a>
            </p>
            <p style="margin:0 0 10px;font-size:12.5px;color:#475569;">
              This link expires after <strong>{expires_minutes} minutes</strong> and can only be used once.
            </p>
            <p style="margin:0;font-size:12px;color:#64748b;">
              If you did not request this password reset, you can safely ignore this email.
            </p>
          </td>
        </tr>
        <tr>
          <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:12px 24px;font-size:11px;color:#64748b;">
            Regards, Road Damage Monitoring System
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body></html>"""

    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender_email)) if sender_name else sender_email
    msg["To"] = ", ".join(to_list)
    msg["Subject"] = subject
    msg.set_content(plain)
    msg.add_alternative(html_body, subtype="html")
    try:
        _smtp_send(cfg, msg, to_list)
        db.add_email_log(None, ", ".join(to_list), "", subject, "password_reset", "Sent")
        return {"ok": True}
    except Exception as e:
        # Never record the reset URL or token in error logs
        db.add_email_log(None, ", ".join(to_list), "", subject, "password_reset", "Failed", type(e).__name__)
        raise
