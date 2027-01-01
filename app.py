import os
import re
import sys
import math
import json
import uuid
import time
import shutil
import threading
import datetime
import mimetypes
import importlib.util
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import cv2
import numpy as np

import database as db
import report_gen
import email_service
import auth
import api_extensions

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
RESULT_DIR = os.path.join(DATA_DIR, "results")
REPORT_DIR = os.path.join(DATA_DIR, "reports")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
FRONTEND_DIST = os.path.join(BASE_DIR, "frontend", "dist")

for _d in (UPLOAD_DIR, RESULT_DIR, REPORT_DIR):
    os.makedirs(_d, exist_ok=True)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB

# ── LAZY BACKEND ENGINE LOADER ────────────────────────────────────────────────
_ENGINE_LOCK = threading.Lock()
_ENGINE = None


def _get_engine():
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE
        backend_path = os.path.join(BASE_DIR, "Semantic segmentation ai.py")
        spec = importlib.util.spec_from_file_location("road_seg_backend", backend_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        device, dlabel = mod.get_device()
        seg = mod.SceneSegmenter(device)
        yolo = mod.YOLOSegmenter(device)
        _ENGINE = {"mod": mod, "device": device, "dlabel": dlabel, "seg": seg, "yolo": yolo}
        return _ENGINE


def _safe_filename(name):
    base = os.path.basename(name or "upload")
    return re.sub(r"[^A-Za-z0-9._ ()-]", "_", base).strip() or "upload"


# ── PIPELINE WORKER (implements Architecture Steps 3 -> 10) ───────────────────
_JOB_SEMAPHORE = threading.Semaphore(1)


def _process_frame_full(eng, frame, px_per_m, frame_idx, total_frames, fps_val, ms_val, run_models=True, prev_dl=None, prev_yr=None):
    m = eng["mod"]
    H, W = frame.shape[:2]

    # Step 4 & 5: CNN Feature Extraction (LRASPP-MobileNetV3) + YOLO Detection
    if run_models or prev_dl is None:
        t0 = time.perf_counter()
        dl_lbl = eng["seg"].predict(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), H, W)
        yr = eng["yolo"].predict(frame)
        ms_val = (time.perf_counter() - t0) * 1000.0
    else:
        dl_lbl, yr = prev_dl, prev_yr

    # Step 3/5/6: Road segmentation + Pothole/Crack detection, classification & sizing
    scene, road_mask, is_drone = m.heuristic_scene(frame)
    potholes = m.detect_potholes(frame, road_mask, is_drone)
    ph_mask = np.zeros((H, W), dtype=bool)
    for d in potholes:
        ph_mask |= d["mask"]
    cracks = m.detect_cracks(frame, road_mask, ph_mask, is_drone)
    detections = potholes + cracks
    cones = m.detect_cones(frame, scene)

    col, alp, edg, names = m.build_layers(H, W, scene, dl_lbl, yr, detections, cones)
    out = m.composite(frame, col, alp, edg)
    m.draw_distress_boxes(out, detections, px_per_m)

    counts = {}
    for d in detections:
        counts[d["type"]] = counts.get(d["type"], 0) + 1

    m.hud(
        out,
        fps_val,
        frame_idx,
        total_frames,
        ms_val,
        eng["dlabel"],
        names,
        datetime.datetime.now().strftime("%H:%M:%S"),
        counts,
        px_per_m,
    )
    return out, detections, counts, names, is_drone, dl_lbl, yr, ms_val


def _run_inspection_job(insp_id):
    with _JOB_SEMAPHORE:
        rec = db.get_inspection(insp_id, include_detections=False)
        if not rec:
            return
        try:
            px_per_m = rec.get("px_per_m")
            media_type = rec["media_type"]
            upload_path = rec["upload_path"]
            frame_step = max(1, int(rec.get("frame_step") or 5))

            insp_res_dir = os.path.join(RESULT_DIR, insp_id)
            kf_dir = os.path.join(insp_res_dir, "keyframes")
            os.makedirs(kf_dir, exist_ok=True)

            # Step 3: Preprocessing
            db.update_inspection(
                insp_id,
                status="processing",
                current_step=3,
                progress=0.10,
                message="Step 3/10: Preprocessing — loading media, resizing & normalizing...",
            )
            db.sync_complaint_by_inspection(insp_id, status="AI Processing")

            # Step 4: Load CNN + YOLO models
            db.update_inspection(
                insp_id,
                current_step=4,
                progress=0.18,
                message="Step 4/10: Initializing CNN (LRASPP-MobileNetV3) & YOLOv8n-seg models...",
            )
            eng = _get_engine()
            m = eng["mod"]
            db.update_inspection(insp_id, device=eng["dlabel"])

            detection_rows = []
            all_names = set()
            total_counts = {
                "pothole": 0,
                "longitudinal crack": 0,
                "transverse crack": 0,
                "alligator crack": 0,
            }
            orig_preview = os.path.join(insp_res_dir, "original.jpg")
            ann_preview = os.path.join(insp_res_dir, "annotated.jpg")
            out_video_path = ""
            keyframes = []
            is_drone_any = False
            last_ms = 0.0
            W = H = 0
            fps_in = 0.0
            tot_frames = 1
            proc_frames = 0

            if media_type == "image":
                raw = cv2.imread(upload_path)
                if raw is None:
                    raise ValueError("Unable to decode uploaded image.")
                scale = min(1.0, 1280 / max(raw.shape[1], 1))
                W = int(raw.shape[1] * scale)
                H = int(raw.shape[0] * scale)
                frame = cv2.resize(raw, (W, H)) if scale < 1.0 else raw.copy()
                cv2.imwrite(orig_preview, frame, [cv2.IMWRITE_JPEG_QUALITY, 90])

                db.update_inspection(
                    insp_id,
                    current_step=5,
                    progress=0.45,
                    width=W,
                    height=H,
                    total_frames=1,
                    message="Step 5/10: Detecting & localizing road damage (YOLOv8n-seg + Distress Localizer)...",
                )
                out, detections, counts, names, is_drone, _, _, last_ms = _process_frame_full(
                    eng, frame, px_per_m, 1, 1, 1.0, 0.0, run_models=True
                )
                is_drone_any = is_drone
                all_names.update(names)
                for k, v in counts.items():
                    total_counts[k] = total_counts.get(k, 0) + v

                db.update_inspection(
                    insp_id,
                    current_step=6,
                    progress=0.72,
                    message="Step 6/10: Classifying damage types & measuring sizes/lengths...",
                )
                cv2.imwrite(ann_preview, out, [cv2.IMWRITE_JPEG_QUALITY, 92])
                kf_name = "kf_00000.jpg"
                cv2.imwrite(os.path.join(kf_dir, kf_name), out, [cv2.IMWRITE_JPEG_QUALITY, 88])
                keyframes.append({
                    "file": kf_name,
                    "frame_idx": 0,
                    "counts": counts,
                    "total": sum(counts.values()),
                })

                for d in detections:
                    x, y, bw, bh = d["bbox"]
                    detection_rows.append((
                        insp_id, 0, d["type"],
                        int(x), int(y), int(bw), int(bh),
                        float(d["area_px"]), float(d["length_px"]), float(d["width_px"]),
                        m.fmt_area(d["area_px"], px_per_m),
                        m.fmt_len(d["length_px"], px_per_m),
                        m.fmt_size(bw, bh, px_per_m),
                    ))
                proc_frames = 1

            else:
                cap = cv2.VideoCapture(upload_path)
                if not cap.isOpened():
                    raise ValueError("Unable to open uploaded video.")
                tot_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
                fps_in = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
                raw_w = max(1, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)))
                raw_h = max(1, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
                scale = min(1.0, 1280 / raw_w)
                W = int(raw_w * scale)
                H = int(raw_h * scale)

                out_video_path = os.path.join(insp_res_dir, "annotated.mp4")
                out_fps = max(2.0, round(fps_in / frame_step, 2))
                writer = cv2.VideoWriter(out_video_path, cv2.VideoWriter_fourcc(*"mp4v"), out_fps, (W, H))

                db.update_inspection(
                    insp_id,
                    current_step=5,
                    progress=0.26,
                    width=W,
                    height=H,
                    fps=fps_in,
                    total_frames=tot_frames,
                    message=f"Step 5/10: Analyzing video ({tot_frames} frames, step={frame_step})...",
                )

                indices = list(range(0, tot_frames, frame_step))
                # Cap preview keyframes to <= 20 evenly spaced frames plus keep track of peak damage frame
                max_kf = 20
                kf_save_every = max(1, len(indices) // max_kf)
                best_score = -1
                best_orig = None
                best_ann = None
                prev_dl = None
                prev_yr = None
                t_start = time.time()

                # Run deep models every 3rd sampled frame for balanced speed & accuracy
                deep_every = 3
                for step_i, fi in enumerate(indices):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
                    ok, raw = cap.read()
                    if not ok:
                        continue
                    frame = cv2.resize(raw, (W, H)) if scale < 1.0 else raw.copy()
                    run_deep = (step_i % deep_every == 0)
                    elapsed = max(time.time() - t_start, 1e-3)
                    cur_fps = (step_i + 1) / elapsed

                    out, detections, counts, names, is_drone, prev_dl, prev_yr, last_ms = _process_frame_full(
                        eng, frame, px_per_m, fi, tot_frames, cur_fps, last_ms,
                        run_models=run_deep, prev_dl=prev_dl, prev_yr=prev_yr,
                    )
                    if is_drone:
                        is_drone_any = True
                    all_names.update(names)
                    for k, v in counts.items():
                        total_counts[k] = total_counts.get(k, 0) + v

                    writer.write(out)
                    proc_frames += 1

                    frame_score = (
                        counts.get("pothole", 0) * 3
                        + counts.get("alligator crack", 0) * 4
                        + counts.get("longitudinal crack", 0)
                        + counts.get("transverse crack", 0)
                    )
                    if frame_score > best_score:
                        best_score = frame_score
                        best_orig = frame.copy()
                        best_ann = out.copy()

                    if step_i % kf_save_every == 0 or step_i == len(indices) - 1:
                        kf_name = f"kf_{fi:05d}.jpg"
                        cv2.imwrite(os.path.join(kf_dir, kf_name), out, [cv2.IMWRITE_JPEG_QUALITY, 85])
                        keyframes.append({
                            "file": kf_name,
                            "frame_idx": fi,
                            "counts": counts,
                            "total": sum(counts.values()),
                        })

                    # Keep DB detection list reasonable (store detections from keyframes + first 600 total)
                    if len(detection_rows) < 600:
                        for d in detections:
                            x, y, bw, bh = d["bbox"]
                            detection_rows.append((
                                insp_id, int(fi), d["type"],
                                int(x), int(y), int(bw), int(bh),
                                float(d["area_px"]), float(d["length_px"]), float(d["width_px"]),
                                m.fmt_area(d["area_px"], px_per_m),
                                m.fmt_len(d["length_px"], px_per_m),
                                m.fmt_size(bw, bh, px_per_m),
                            ))

                    if step_i % 3 == 0 or step_i == len(indices) - 1:
                        frac = (step_i + 1) / max(len(indices), 1)
                        db.update_inspection(
                            insp_id,
                            current_step=5 if frac < 0.7 else 6,
                            progress=round(0.26 + frac * 0.50, 3),
                            processed_frames=proc_frames,
                            inference_ms=round(last_ms, 1),
                            message=f"Step {'5' if frac < 0.7 else '6'}/10: Analyzed {proc_frames}/{len(indices)} sampled frames (frame {fi}/{tot_frames})",
                        )

                cap.release()
                writer.release()

                if best_orig is not None:
                    cv2.imwrite(orig_preview, best_orig, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if best_ann is not None:
                    cv2.imwrite(ann_preview, best_ann, [cv2.IMWRITE_JPEG_QUALITY, 92])

            # Step 7: Report Generation (PDF + CSV)
            sev = report_gen.compute_severity(
                total_counts.get("pothole", 0),
                total_counts.get("longitudinal crack", 0),
                total_counts.get("transverse crack", 0),
                total_counts.get("alligator crack", 0),
            )
            db.update_inspection(
                insp_id,
                current_step=7,
                progress=0.84,
                processed_frames=proc_frames,
                width=W,
                height=H,
                fps=fps_in,
                total_frames=tot_frames,
                is_drone=1 if is_drone_any else 0,
                inference_ms=round(last_ms, 1),
                pothole_count=total_counts.get("pothole", 0),
                longitudinal_count=total_counts.get("longitudinal crack", 0),
                transverse_count=total_counts.get("transverse crack", 0),
                alligator_count=total_counts.get("alligator crack", 0),
                severity=sev,
                scene_classes_json=json.dumps(sorted(all_names)),
                keyframes_json=json.dumps(keyframes),
                original_preview_path=orig_preview if os.path.exists(orig_preview) else "",
                annotated_preview_path=ann_preview if os.path.exists(ann_preview) else "",
                result_path=out_video_path if (out_video_path and os.path.exists(out_video_path)) else ann_preview,
                message="Step 7/10: Generating PDF & CSV inspection reports...",
            )

            # Save detections to SQLite first (Step 8)
            db.replace_detections(insp_id, detection_rows)

            full_rec = db.get_inspection(insp_id, include_detections=True)
            csv_path = os.path.join(REPORT_DIR, f"{insp_id}_report.csv")
            pdf_path = os.path.join(REPORT_DIR, f"{insp_id}_report.pdf")
            report_gen.generate_csv_report(full_rec, full_rec["detections"], csv_path)
            report_gen.generate_pdf_report(full_rec, full_rec["detections"], pdf_path)

            # Step 8, 9, 10: Stored in DB, ready for Official verification & UI display
            done_msg = "Completed — report saved to database & ready for Official verification."
            db.update_inspection(
                insp_id,
                status="completed",
                current_step=10,
                progress=1.0,
                csv_report_path=csv_path,
                pdf_report_path=pdf_path,
                message=done_msg,
            )
            comp = db.sync_complaint_by_inspection(insp_id, status="Official Review", severity=sev)
            if rec.get("created_by"):
                db.add_notification(
                    rec["created_by"],
                    "AI Inspection Completed",
                    f"Analysis finished for {rec.get('road_name') or rec['filename']} (Severity: {sev}). Awaiting official review.",
                    "success",
                    comp["id"] if comp else insp_id,
                )
            api_extensions.notify_matching_officials(
                db.get_inspection(insp_id, include_detections=False) or rec,
                "New Inspection Ready for Review",
                f"{rec.get('road_name') or rec['filename']} ({sev} severity) completed AI processing.",
                "info",
                insp_id,
            )

            # Optional Auto-Email to matched area officials when SMTP + auto-send enabled
            email_service.sync_env_officials()
            smtp_cfg = email_service.get_smtp_config(include_secret=False)
            if smtp_cfg.get("smtp_auto_send") and smtp_cfg.get("configured"):
                latest = db.get_inspection(insp_id, include_detections=True)
                matched = db.match_officials_for_inspection(latest)
                if matched:
                    to_addrs = ", ".join(o["email"] for o in matched)
                    cc_addrs = ", ".join(o["cc_emails"] for o in matched if o.get("cc_emails"))
                    try:
                        email_service.dispatch_report_email(
                            latest, to_addrs, cc_addrs, reports_dir=REPORT_DIR
                        )
                        db.update_inspection(
                            insp_id,
                            message=f"Completed & report emailed to {to_addrs}.",
                        )
                    except Exception as mail_err:
                        db.update_inspection(
                            insp_id,
                            message=f"Completed — auto-email failed: {mail_err}",
                        )
        except Exception as e:
            db.update_inspection(
                insp_id,
                status="failed",
                error=str(e),
                message=f"Processing failed: {e}",
            )
            if rec.get("created_by"):
                db.add_notification(
                    rec["created_by"],
                    "AI Processing Failed",
                    f"Inspection of {rec.get('road_name') or rec['filename']} failed: {e}",
                    "warning",
                    insp_id,
                )


# ── MULTIPART FORM PARSER (Python 3.13 compatible, no cgi module) ─────────────
def _parse_multipart_multi(rfile, content_type, content_length):
    """Parse multipart/form-data preserving multiple files under the same field name."""
    if content_length <= 0 or content_length > MAX_UPLOAD_BYTES:
        raise ValueError(f"Invalid upload size ({content_length} bytes). Max is {MAX_UPLOAD_BYTES // (1024*1024)} MB.")
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type)
    if not m:
        raise ValueError("Missing multipart boundary.")
    boundary = (m.group(1) or m.group(2)).encode("latin-1")
    delim = b"--" + boundary
    body = rfile.read(content_length)
    parts = body.split(delim)

    fields = {}
    files = []  # list of (field_name, filename, content_type, bytes)
    for part in parts[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        sep = part.find(b"\r\n\r\n")
        if sep == -1:
            continue
        raw_hdr = part[:sep].decode("utf-8", errors="replace")
        payload = part[sep + 4 :]

        nm_m = re.search(r'name="([^"]+)"', raw_hdr)
        if not nm_m:
            continue
        field_name = nm_m.group(1)
        fn_m = re.search(r'filename="([^"]*)"', raw_hdr)
        if fn_m:
            ct_m = re.search(r'Content-Type:\s*([^\r\n;]+)', raw_hdr, re.IGNORECASE)
            part_ct = ct_m.group(1).strip() if ct_m else ""
            if fn_m.group(1) and payload:
                files.append((field_name, fn_m.group(1), part_ct, payload))
        else:
            fields[field_name] = payload.decode("utf-8", errors="replace")
    return fields, files


def _parse_multipart(rfile, content_type, content_length):
    fields, file_list = _parse_multipart_multi(rfile, content_type, content_length)
    files = {}
    for field_name, fn, _, payload in file_list:
        files[field_name] = (fn, payload)
    return fields, files


def _parse_bool(val, default=False):
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "on")


# ── LIGHTWEIGHT LOGIN RATE LIMITER (brute-force protection) ───────────────────
_LOGIN_FAIL_LOCK = threading.Lock()
_LOGIN_FAILS = {}  # (ip, email) -> list[timestamp]
_LOGIN_MAX_FAILS = 10
_LOGIN_WINDOW_SEC = 300


def _login_is_limited(ip, email):
    now = time.time()
    key = (ip or "", (email or "").lower())
    with _LOGIN_FAIL_LOCK:
        recent = [t for t in _LOGIN_FAILS.get(key, []) if now - t < _LOGIN_WINDOW_SEC]
        _LOGIN_FAILS[key] = recent
        return len(recent) >= _LOGIN_MAX_FAILS


def _record_login_fail(ip, email):
    now = time.time()
    key = (ip or "", (email or "").lower())
    with _LOGIN_FAIL_LOCK:
        recent = [t for t in _LOGIN_FAILS.get(key, []) if now - t < _LOGIN_WINDOW_SEC]
        recent.append(now)
        _LOGIN_FAILS[key] = recent


def _clear_login_fails(ip, email):
    key = (ip or "", (email or "").lower())
    with _LOGIN_FAIL_LOCK:
        _LOGIN_FAILS.pop(key, None)


def _is_within_dir(base_dir, target_path):
    try:
        base_abs = os.path.abspath(base_dir)
        targ_abs = os.path.abspath(target_path)
        return os.path.commonpath([base_abs, targ_abs]) == base_abs
    except ValueError:
        return False


# ── HTTP HANDLER ──────────────────────────────────────────────────────────────
class RoadDamageHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Clean concise logs
        if "/api/inspections" in (args[0] if args else "") and "200" in str(args[1] if len(args) > 1 else ""):
            return
        sys.stderr.write(f"[HTTP] {self.address_string()} - {format % args}\n")

    def _add_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")

    def _read_json(self, max_bytes=1_048_576):
        raw_len = self.headers.get("Content-Length", "0")
        clen = int(raw_len)
        if clen < 0 or clen > max_bytes:
            raise ValueError("Invalid JSON request size.")
        if clen == 0:
            return {}
        data = self.rfile.read(clen).decode("utf-8")
        obj = json.loads(data)
        if not isinstance(obj, dict):
            raise ValueError("JSON body must be an object.")
        return obj

    def _send_json(self, payload, status=200, extra_headers=None):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._add_security_headers()
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _current_user(self):
        return auth.get_session_user(self.headers)

    def _require_csrf_if_cookie(self):
        _, source = auth.extract_request_token(self.headers)
        if source == "cookie" and not auth.is_same_origin_request(self.headers):
            self._send_json({"error": "Cross-origin request blocked (CSRF protection)."}, 403)
            return False
        return True

    def _require_auth(self, roles=None, check_csrf=False):
        user = self._current_user()
        if not user:
            self._send_json({"error": "Authentication required. Please sign in."}, 401)
            return None
        if check_csrf and not self._require_csrf_if_cookie():
            return None
        if roles and user.get("role") not in roles:
            self._send_json({"error": f"Access denied. Requires role: {', '.join(roles)}."}, 403)
            return None
        return user

    def _session_cookie_header(self, token, clear=False):
        if clear:
            return ("Set-Cookie", f"{auth.SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")
        max_age = auth.SESSION_DAYS * 86400
        return ("Set-Cookie", f"{auth.SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}")

    def _send_file(self, path, content_type=None, download_name=None):
        if not path or not os.path.isfile(path):
            self._send_json({"error": "File not found"}, 404)
            return
        size = os.path.getsize(path)
        ctype = content_type or mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self._add_security_headers()
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{_safe_filename(download_name)}"')
        self.end_headers()
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            react_index = os.path.join(FRONTEND_DIST, "index.html")
            if os.path.isfile(react_index):
                self._send_file(react_index, "text/html; charset=utf-8")
            else:
                self._send_file(os.path.join(TEMPLATES_DIR, "index.html"), "text/html; charset=utf-8")
            return

        if path.startswith("/assets/"):
            rel = path.lstrip("/")
            full = os.path.normpath(os.path.join(FRONTEND_DIST, rel))
            if not _is_within_dir(FRONTEND_DIST, full):
                self._send_json({"error": "Forbidden"}, 403)
                return
            self._send_file(full)
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            full = os.path.normpath(os.path.join(STATIC_DIR, rel))
            if not _is_within_dir(STATIC_DIR, full):
                self._send_json({"error": "Forbidden"}, 403)
                return
            self._send_file(full)
            return

        if path == "/api/auth/me":
            user = self._current_user()
            if not user:
                self._send_json({"authenticated": False, "user": None}, 401)
                return
            clean = {k: v for k, v in user.items() if k != "_token"}
            if clean.get("role") in ("official", "admin"):
                clean["smtp_configured"] = bool(email_service.get_smtp_config(include_secret=False).get("configured"))
            self._send_json({"authenticated": True, "user": clean})
            return

        if path == "/api/admin/overview":
            if not self._require_auth(("admin",)):
                return
            self._send_json({
                "overview": db.get_admin_overview(),
                "stats": db.get_stats(),
                "activity": db.list_activity_logs(120),
                "smtp": email_service.get_smtp_config(include_secret=False),
            })
            return

        if path == "/api/admin/users":
            if not self._require_auth(("admin",)):
                return
            self._send_json({"users": db.list_users()})
            return

        if path == "/api/stats":
            user = self._require_auth()
            if not user:
                return
            if user["role"] == "admin":
                self._send_json(db.get_stats())
            else:
                visible = [x for x in db.list_inspections(500) if auth.can_view_inspection(user, x)]
                self._send_json({
                    "total_inspections": len(visible),
                    "completed_inspections": sum(1 for x in visible if x.get("status") == "completed"),
                    "total_potholes": sum(int(x.get("pothole_count", 0)) for x in visible),
                    "total_longitudinal": sum(int(x.get("longitudinal_count", 0)) for x in visible),
                    "total_transverse": sum(int(x.get("transverse_count", 0)) for x in visible),
                    "total_alligator": sum(int(x.get("alligator_count", 0)) for x in visible),
                    "dispatched_count": sum(1 for x in visible if x.get("authority_status") == "Dispatched"),
                    "resolved_count": sum(1 for x in visible if x.get("authority_status") == "Resolved"),
                })
            return

        if path == "/api/samples":
            if not self._require_auth():
                return
            samples = []
            for name in sorted(os.listdir(BASE_DIR)):
                ext = os.path.splitext(name)[1].lower()
                if ext in VIDEO_EXTS or ext in IMAGE_EXTS:
                    if name.lower().startswith("output_"):
                        continue
                    fp = os.path.join(BASE_DIR, name)
                    if os.path.isfile(fp):
                        samples.append({
                            "name": name,
                            "type": "video" if ext in VIDEO_EXTS else "image",
                            "size_mb": round(os.path.getsize(fp) / 1048576, 2),
                        })
            self._send_json({"samples": samples})
            return

        if path == "/api/inspections":
            user = self._require_auth()
            if not user:
                return
            rows = [x for x in db.list_inspections(200) if auth.can_view_inspection(user, x)]
            self._send_json({"inspections": rows})
            return

        if path == "/api/officials":
            if not self._require_auth(("official", "admin")):
                return
            email_service.sync_env_officials()
            self._send_json({"officials": db.list_officials()})
            return

        if path == "/api/email/config":
            if not self._require_auth(("admin",)):
                return
            self._send_json({
                "config": email_service.get_smtp_config(include_secret=False),
                "presets": email_service.PRESETS,
            })
            return

        if path == "/api/email/logs":
            user = self._require_auth(("official", "admin"))
            if not user:
                return
            qs = parse_qs(parsed.query)
            insp_filter = qs.get("inspection_id", [None])[0]
            if insp_filter and user["role"] == "official":
                rec = db.get_inspection(insp_filter, include_detections=False)
                if not rec or not auth.can_view_inspection(user, rec):
                    self._send_json({"error": "Access denied for this area."}, 403)
                    return
            logs = db.list_email_logs(insp_filter, 60)
            if user["role"] == "official":
                kw_raw = (user.get("area_keyword") or "").strip().lower()
                if kw_raw and kw_raw not in ("all", "default"):
                    visible_ids = {
                        x["id"] for x in db.list_inspections(500)
                        if auth.can_view_inspection(user, x)
                    }
                    logs = [l for l in logs if l.get("inspection_id") in visible_ids]
            self._send_json({"logs": logs})
            return

        m_eml = re.fullmatch(r"/api/email/eml/(\d+)", path)
        if m_eml:
            user = self._require_auth(("official", "admin"))
            if not user:
                return
            log_id = int(m_eml.group(1))
            target = db.get_email_log_by_id(log_id)
            if not target or not target.get("eml_path"):
                self._send_json({"error": "EML file not found"}, 404)
                return
            if user["role"] == "official":
                insp_id = target.get("inspection_id")
                if insp_id:
                    rec = db.get_inspection(insp_id, include_detections=False)
                    if not rec or not auth.can_view_inspection(user, rec):
                        self._send_json({"error": "Access denied for this area."}, 403)
                        return
                else:
                    kw_raw = (user.get("area_keyword") or "").strip().lower()
                    if kw_raw and kw_raw not in ("all", "default"):
                        self._send_json({"error": "Access denied."}, 403)
                        return
            eml_path = target["eml_path"]
            if not _is_within_dir(REPORT_DIR, eml_path):
                self._send_json({"error": "Forbidden"}, 403)
                return
            self._send_file(eml_path, "message/rfc822",
                            download_name=os.path.basename(eml_path))
            return

        m_eprev = re.fullmatch(r"/api/inspections/([a-f0-9-]+)/email-preview", path)
        if m_eprev:
            user = self._require_auth(("official", "admin"))
            if not user:
                return
            email_service.sync_env_officials()
            rec = db.get_inspection(m_eprev.group(1), include_detections=True)
            if not rec:
                self._send_json({"error": "Inspection not found"}, 404)
                return
            if not auth.can_view_inspection(user, rec):
                self._send_json({"error": "Access denied for this area."}, 403)
                return
            matched = db.match_officials_for_inspection(rec)
            qs = parse_qs(parsed.query)
            note = (qs.get("note", [""])[0] or "").strip()
            tpl = (qs.get("template", ["report"])[0] or "report").strip()
            subj = (qs.get("subject", [""])[0] or "").strip() or email_service.default_subject(rec, tpl)
            extra_raw = (qs.get("extra_names", [""])[0] or "").strip()
            extra_names = [x.strip() for x in extra_raw.split("|") if x.strip()] if extra_raw else []
            has_img = bool(
                _parse_bool(qs.get("attach_annotated", ["1"])[0], True)
                and rec.get("annotated_preview_path")
                and os.path.isfile(rec["annotated_preview_path"])
            )
            if tpl == "resolved":
                html_doc = email_service.build_resolved_html(
                    rec, note, inline_cid="preview", has_inline_img=has_img, extra_names=extra_names
                )
            elif tpl == "custom":
                html_doc = email_service.build_custom_html(subj, note, extra_names=extra_names, inspection=rec)
            else:
                html_doc = email_service.build_email_html(
                    rec, rec.get("detections") or [], note, inline_cid="preview", has_inline_img=has_img
                )
            if has_img:
                html_doc = html_doc.replace("cid:preview", f"/api/media/{rec['id']}/annotated")
            self._send_json({
                "matched_officials": matched,
                "default_to": ", ".join(o["email"] for o in matched),
                "default_cc": ", ".join(o["cc_emails"] for o in matched if o.get("cc_emails")),
                "default_subject": subj,
                "html": html_doc,
            })
            return

        m_insp = re.fullmatch(r"/api/inspections/([a-f0-9-]+)", path)
        if m_insp:
            user = self._require_auth()
            if not user:
                return
            email_service.sync_env_officials()
            rec = db.get_inspection(m_insp.group(1), include_detections=True)
            if not rec:
                self._send_json({"error": "Inspection not found"}, 404)
                return
            if not auth.can_view_inspection(user, rec):
                self._send_json({"error": "Access denied to this inspection."}, 403)
                return
            if user["role"] in ("official", "admin"):
                rec["matched_officials"] = db.match_officials_for_inspection(rec)
            else:
                rec["matched_officials"] = []
            self._send_json(rec)
            return

        m_media = re.fullmatch(r"/api/media/([a-f0-9-]+)/([a-z]+)", path)
        if m_media:
            user = self._require_auth()
            if not user:
                return
            insp_id, kind = m_media.group(1), m_media.group(2)
            rec = db.get_inspection(insp_id, include_detections=False)
            if not rec:
                self._send_json({"error": "Not found"}, 404)
                return
            if not auth.can_view_inspection(user, rec):
                self._send_json({"error": "Access denied."}, 403)
                return
            if kind == "original":
                self._send_file(rec.get("original_preview_path"), "image/jpeg")
            elif kind == "annotated":
                self._send_file(rec.get("annotated_preview_path"), "image/jpeg")
            elif kind == "video":
                self._send_file(rec.get("result_path"), "video/mp4",
                                download_name=f"annotated_{insp_id[:8]}.mp4")
            elif kind == "pdf":
                self._send_file(rec.get("pdf_report_path"), "application/pdf",
                                download_name=f"road_damage_report_{insp_id[:8]}.pdf")
            elif kind == "csv":
                self._send_file(rec.get("csv_report_path"), "text/csv; charset=utf-8",
                                download_name=f"road_damage_report_{insp_id[:8]}.csv")
            else:
                self._send_json({"error": "Unknown media kind"}, 400)
            return

        m_kf = re.fullmatch(r"/api/media/([a-f0-9-]+)/keyframe/(kf_\d+\.jpg)", path)
        if m_kf:
            user = self._require_auth()
            if not user:
                return
            insp_id, kf_name = m_kf.group(1), m_kf.group(2)
            rec = db.get_inspection(insp_id, include_detections=False)
            if not rec or not auth.can_view_inspection(user, rec):
                self._send_json({"error": "Access denied."}, 403)
                return
            fp = os.path.join(RESULT_DIR, insp_id, "keyframes", kf_name)
            self._send_file(fp, "image/jpeg")
            return

        if api_extensions.handle_get(self, path, parsed):
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        # ── PUBLIC AUTH ROUTES ──
        if path == "/api/auth/register":
            try:
                body = self._read_json()
                name = (body.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "Full name is required."}, 400)
                    return
                em = auth.validate_email(body.get("email", ""))
                pwd = auth.validate_password(body.get("password", ""), strict=True)
                if db.get_user_by_email(em):
                    self._send_json({"error": "An account with this email already exists."}, 409)
                    return
                uid = db.create_user(
                    name, em, auth.hash_password(pwd), role="user",
                    department="Public / Citizen", area_keyword="",
                    phone=(body.get("phone") or "").strip()[:40],
                    district=(body.get("district") or "").strip()[:100],
                    mandal=(body.get("mandal") or "").strip()[:100],
                    village=(body.get("village") or "").strip()[:100],
                )
                db.touch_user_login(uid)
                user = auth.public_user(db.get_user_by_id(uid))
                token, _ = auth.create_session_token(uid)
                ip = self.client_address[0] if self.client_address else ""
                db.add_activity(user, "register", em, "New citizen account registered", ip)
                self._send_json(
                    {"user": user, "token": token},
                    201,
                    extra_headers=[self._session_cookie_header(token)],
                )
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/auth/login":
            try:
                body = self._read_json()
                em = (body.get("email") or "").strip().lower()
                pwd = body.get("password") or ""
                ip = self.client_address[0] if self.client_address else ""
                if _login_is_limited(ip, em):
                    self._send_json({"error": "Too many failed login attempts. Please wait 5 minutes."}, 429)
                    return
                row = db.get_user_by_email(em)
                if not row or not auth.verify_password(pwd, row.get("password_hash", "")):
                    _record_login_fail(ip, em)
                    self._send_json({"error": "Invalid email or password."}, 401)
                    return
                if not row.get("is_active", 1):
                    self._send_json({"error": "This account has been deactivated by an administrator."}, 403)
                    return
                _clear_login_fails(ip, em)
                db.touch_user_login(row["id"])
                user = auth.public_user(db.get_user_by_id(row["id"]))
                if user.get("role") in ("official", "admin"):
                    user["smtp_configured"] = bool(email_service.get_smtp_config(include_secret=False).get("configured"))
                token, _ = auth.create_session_token(row["id"])
                db.add_activity(user, "login", em, f"Signed in as {user['role']}")
                self._send_json(
                    {"user": user, "token": token},
                    200,
                    extra_headers=[self._session_cookie_header(token)],
                )
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/auth/logout":
            if not self._require_csrf_if_cookie():
                return
            tok, _ = auth.extract_request_token(self.headers)
            user = self._current_user()
            if tok:
                db.delete_session(auth.hash_token(tok))
                db.delete_session(tok)
            if user:
                db.add_activity(user, "logout", user["email"], "Signed out")
            self._send_json({"ok": True}, 200, extra_headers=[self._session_cookie_header("", clear=True)])
            return

        if api_extensions.handle_post(self, path, _parse_multipart_multi):
            return

        # ── ADMIN USER MANAGEMENT ──
        if path == "/api/admin/users":
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            try:
                body = self._read_json()
                name = (body.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "Name is required."}, 400)
                    return
                em = auth.validate_email(body.get("email", ""))
                pwd = auth.validate_password(body.get("password", ""))
                role = (body.get("role") or "user").strip().lower()
                if role not in auth.VALID_ROLES:
                    self._send_json({"error": "Invalid role."}, 400)
                    return
                if db.get_user_by_email(em):
                    self._send_json({"error": "Email already exists."}, 409)
                    return
                uid = db.create_user(
                    name, em, auth.hash_password(pwd), role,
                    (body.get("department") or "").strip(),
                    (body.get("area_keyword") or "").strip(),
                    phone=(body.get("phone") or "").strip()[:40],
                    district=(body.get("district") or "").strip()[:100],
                    mandal=(body.get("mandal") or "").strip()[:100],
                    village=(body.get("village") or "").strip()[:100],
                )
                db.add_activity(admin_user, "user_created", em, f"Created {role} account")
                self._send_json({"id": uid, "users": db.list_users()}, 201)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        m_au = re.fullmatch(r"/api/admin/users/(\d+)", path)
        if m_au:
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            uid = int(m_au.group(1))
            target = db.get_user_by_id(uid)
            if not target:
                self._send_json({"error": "User not found."}, 404)
                return
            try:
                body = self._read_json()
                updates = {}
                revoke_sessions = False
                if "name" in body and str(body["name"]).strip():
                    updates["name"] = str(body["name"]).strip()
                if "department" in body:
                    updates["department"] = str(body["department"]).strip()
                if "area_keyword" in body:
                    updates["area_keyword"] = str(body["area_keyword"]).strip()
                for jf in ("phone", "district", "mandal", "village"):
                    if jf in body:
                        updates[jf] = str(body[jf] or "").strip()[:100]
                if "role" in body:
                    new_role = str(body["role"]).strip().lower()
                    if new_role not in auth.VALID_ROLES:
                        self._send_json({"error": "Invalid role."}, 400)
                        return
                    if uid == admin_user["id"] and new_role != "admin":
                        self._send_json({"error": "You cannot demote your own admin account."}, 400)
                        return
                    updates["role"] = new_role
                if "is_active" in body:
                    active = bool(body["is_active"])
                    if uid == admin_user["id"] and not active:
                        self._send_json({"error": "You cannot deactivate your own admin account."}, 400)
                        return
                    updates["is_active"] = 1 if active else 0
                    if not active:
                        revoke_sessions = True
                if body.get("password"):
                    updates["password_hash"] = auth.hash_password(auth.validate_password(body["password"]))
                    revoke_sessions = True
                db.update_user(uid, **updates)
                if revoke_sessions:
                    db.delete_user_sessions(uid)
                db.add_activity(admin_user, "user_updated", target["email"], f"Updated fields: {', '.join(k for k in updates if k != 'password_hash')}")
                self._send_json({"users": db.list_users()})
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/upload":
            user = self._require_auth(check_csrf=True)
            if not user:
                return
            try:
                ctype = self.headers.get("Content-Type", "")
                clen = int(self.headers.get("Content-Length", "0"))
                fields, files = _parse_multipart(self.rfile, ctype, clen)
                if "file" not in files:
                    self._send_json({"error": "No file uploaded."}, 400)
                    return
                orig_name, payload = files["file"]
                if not payload:
                    self._send_json({"error": "Uploaded file is empty."}, 400)
                    return
                safe_name = _safe_filename(orig_name)
                ext = os.path.splitext(safe_name)[1].lower()
                if ext in IMAGE_EXTS:
                    media_type = "image"
                elif ext in VIDEO_EXTS:
                    media_type = "video"
                else:
                    self._send_json({"error": f"Unsupported file type: {ext}"}, 400)
                    return

                insp_id = str(uuid.uuid4())
                upload_path = os.path.join(UPLOAD_DIR, f"{insp_id}{ext}")
                with open(upload_path, "wb") as f:
                    f.write(payload)

                px_per_m = None
                raw_ppm = (fields.get("px_per_m") or "").strip()
                if raw_ppm:
                    val = float(raw_ppm)
                    if not math.isfinite(val) or val <= 0:
                        raise ValueError("px_per_m must be a positive finite number.")
                    px_per_m = val

                frame_step = 5
                raw_step = (fields.get("frame_step") or "").strip()
                if raw_step:
                    frame_step = max(1, min(30, int(raw_step)))

                loc_str = (fields.get("location") or "").strip()
                lat, lon = api_extensions.parse_lat_lon(
                    loc_str,
                    fields.get("latitude", ""),
                    fields.get("longitude", ""),
                )
                road_name = (fields.get("road_name") or "").strip()
                district = (fields.get("district") or "").strip()
                mandal = (fields.get("mandal") or "").strip()
                village = (fields.get("village") or "").strip()
                notes_txt = (fields.get("notes") or "").strip()
                dmg_cat = (fields.get("damage_category") or "").strip()

                db.create_inspection({
                    "id": insp_id,
                    "filename": safe_name,
                    "media_type": media_type,
                    "road_name": road_name,
                    "location": loc_str,
                    "notes": notes_txt,
                    "district": district,
                    "mandal": mandal,
                    "village": village,
                    "latitude": lat,
                    "longitude": lon,
                    "damage_category": dmg_cat,
                    "upload_path": upload_path,
                    "px_per_m": px_per_m,
                    "frame_step": frame_step,
                    "created_by": user["id"],
                    "created_by_name": user["name"],
                })
                complaint_id = None
                if user.get("role") == "user":
                    complaint_id = f"CMP-{insp_id[:8].upper()}"
                    db.create_complaint({
                        "id": complaint_id,
                        "inspection_id": insp_id,
                        "citizen_id": user["id"],
                        "title": road_name or safe_name,
                        "description": notes_txt,
                        "damage_category": dmg_cat,
                        "road_name": road_name,
                        "district": district,
                        "mandal": mandal,
                        "village": village,
                        "location": loc_str,
                        "latitude": lat,
                        "longitude": lon,
                        "severity": "Low",
                        "status": "Submitted",
                    })
                    db.add_notification(
                        user["id"],
                        "Complaint Submitted",
                        f"Your complaint {complaint_id} ({road_name or safe_name}) was received and queued for AI analysis.",
                        "info",
                        complaint_id,
                    )
                ip = self.client_address[0] if self.client_address else ""
                db.add_activity(user, "upload", safe_name, f"Uploaded {media_type} ({road_name or 'unnamed'})", ip)
                threading.Thread(target=_run_inspection_job, args=(insp_id,), daemon=True).start()
                self._send_json({"id": insp_id, "complaint_id": complaint_id, "status": "queued"}, 202)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/use-sample":
            user = self._require_auth(check_csrf=True)
            if not user:
                return
            try:
                clen = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}
                name = os.path.basename(body.get("name", ""))
                src = os.path.join(BASE_DIR, name)
                if not name or not os.path.isfile(src):
                    self._send_json({"error": "Sample file not found."}, 404)
                    return
                ext = os.path.splitext(name)[1].lower()
                media_type = "video" if ext in VIDEO_EXTS else "image"
                insp_id = str(uuid.uuid4())
                dst = os.path.join(UPLOAD_DIR, f"{insp_id}{ext}")
                shutil.copy2(src, dst)

                px_per_m = body.get("px_per_m")
                px_per_m = float(px_per_m) if px_per_m and float(px_per_m) > 0 else None
                frame_step = max(1, min(30, int(body.get("frame_step", 15))))

                db.create_inspection({
                    "id": insp_id,
                    "filename": name,
                    "media_type": media_type,
                    "road_name": body.get("road_name", "Sample Road Inspection"),
                    "location": body.get("location", "Workspace Sample"),
                    "notes": body.get("notes", ""),
                    "upload_path": dst,
                    "px_per_m": px_per_m,
                    "frame_step": frame_step,
                    "created_by": user["id"],
                    "created_by_name": user["name"],
                })
                db.add_activity(user, "sample_run", name, f"Started sample analysis (step={frame_step})")
                threading.Thread(target=_run_inspection_job, args=(insp_id,), daemon=True).start()
                self._send_json({"id": insp_id, "status": "queued"}, 202)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/officials":
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            try:
                clen = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}
                email_list = email_service.parse_email_list(body.get("email", ""))
                if not email_list:
                    self._send_json({"error": "Valid email address is required."}, 400)
                    return
                cc_list = email_service.parse_email_list(body.get("cc_emails", ""))
                name = (body.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "Official name is required."}, 400)
                    return
                area_kw = (body.get("area_keyword") or "").strip() or ("Default" if body.get("is_default") else "")
                if not area_kw:
                    self._send_json({"error": "Area / road keyword is required (or mark as Default)."}, 400)
                    return
                oid = db.add_official(
                    area_kw,
                    name,
                    (body.get("department") or "").strip(),
                    ", ".join(email_list),
                    ", ".join(cc_list),
                    bool(body.get("is_default")),
                )
                db.add_activity(admin_user, "official_added", area_kw, f"{name} ({', '.join(email_list)})")
                self._send_json({"id": oid, "officials": db.list_officials()}, 201)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/email/config":
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            try:
                clen = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}
                cfg = email_service.save_smtp_config(body)
                db.add_activity(admin_user, "smtp_updated", cfg.get("smtp_host", ""), f"auto_send={cfg.get('smtp_auto_send')}")
                self._send_json({"config": cfg})
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/email/test":
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            try:
                clen = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}
                res = email_service.send_test_email(body.get("recipient", ""))
                db.add_activity(admin_user, "smtp_test", body.get("recipient", ""), "Sent SMTP test email")
                self._send_json(res)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        if path == "/api/email/compose":
            user = self._require_auth(("official", "admin"), check_csrf=True)
            if not user:
                return
            try:
                ctype = self.headers.get("Content-Type", "")
                clen = int(self.headers.get("Content-Length", "0"))
                extra_atts = []
                if "multipart/form-data" in ctype.lower():
                    fields, file_list = _parse_multipart_multi(self.rfile, ctype, clen)
                    for _, fn, part_ct, data in file_list:
                        extra_atts.append((_safe_filename(fn), data, part_ct))
                else:
                    fields = self._read_json()

                insp_id = (fields.get("inspection_id") or "").strip()
                rec = db.get_inspection(insp_id, include_detections=True) if insp_id else None
                if insp_id and not rec:
                    self._send_json({"error": "Inspection not found."}, 404)
                    return
                if rec and not auth.can_view_inspection(user, rec):
                    self._send_json({"error": "Access denied for this area."}, 403)
                    return
                res = email_service.dispatch_report_email(
                    rec,
                    fields.get("to", ""),
                    fields.get("cc", ""),
                    fields.get("subject", ""),
                    fields.get("note", ""),
                    save_eml_only=_parse_bool(fields.get("save_eml_only"), False),
                    reports_dir=REPORT_DIR,
                    template_type=(fields.get("template_type") or ("report" if rec else "custom")).strip(),
                    attach_pdf=_parse_bool(fields.get("attach_pdf"), True),
                    attach_csv=_parse_bool(fields.get("attach_csv"), True),
                    attach_annotated=_parse_bool(fields.get("attach_annotated"), True),
                    attach_original=_parse_bool(fields.get("attach_original"), False),
                    extra_attachments=extra_atts,
                    mark_resolved=_parse_bool(fields.get("mark_resolved"), False),
                )
                db.add_activity(user, "email_sent", fields.get("to", ""), f"template={fields.get('template_type')} extra={len(extra_atts)}")
                self._send_json(res)
            except Exception as e:
                db.add_activity(user, "email_failed", "", str(e))
                self._send_json({"error": str(e)}, 400)
            return

        m_send = re.fullmatch(r"/api/inspections/([a-f0-9-]+)/send-email", path)
        if m_send:
            user = self._require_auth(("official", "admin"), check_csrf=True)
            if not user:
                return
            insp_id = m_send.group(1)
            try:
                rec = db.get_inspection(insp_id, include_detections=True)
                if not rec:
                    self._send_json({"error": "Inspection not found."}, 404)
                    return
                if not auth.can_view_inspection(user, rec):
                    self._send_json({"error": "Access denied for this area."}, 403)
                    return
                ctype = self.headers.get("Content-Type", "")
                clen = int(self.headers.get("Content-Length", "0"))
                extra_atts = []
                if "multipart/form-data" in ctype.lower():
                    fields, file_list = _parse_multipart_multi(self.rfile, ctype, clen)
                    for _, fn, part_ct, data in file_list:
                        extra_atts.append((_safe_filename(fn), data, part_ct))
                else:
                    fields = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}

                res = email_service.dispatch_report_email(
                    rec,
                    fields.get("to", ""),
                    fields.get("cc", ""),
                    fields.get("subject", ""),
                    fields.get("note", ""),
                    save_eml_only=_parse_bool(fields.get("save_eml_only"), False),
                    reports_dir=REPORT_DIR,
                    template_type=(fields.get("template_type") or "report").strip(),
                    attach_pdf=_parse_bool(fields.get("attach_pdf"), True),
                    attach_csv=_parse_bool(fields.get("attach_csv"), True),
                    attach_annotated=_parse_bool(fields.get("attach_annotated"), True),
                    attach_original=_parse_bool(fields.get("attach_original"), False),
                    extra_attachments=extra_atts,
                    mark_resolved=_parse_bool(fields.get("mark_resolved"), False),
                )
                db.add_activity(user, "email_sent", fields.get("to", ""), f"insp={insp_id[:8]} template={fields.get('template_type')} extra={len(extra_atts)}")
                self._send_json(res)
            except Exception as e:
                db.add_activity(user, "email_failed", insp_id[:8], str(e))
                self._send_json({"error": str(e)}, 400)
            return

        m_auth = re.fullmatch(r"/api/inspections/([a-f0-9-]+)/authority", path)
        if m_auth:
            user = self._require_auth(("official", "admin"), check_csrf=True)
            if not user:
                return
            insp_id = m_auth.group(1)
            try:
                rec = db.get_inspection(insp_id, include_detections=False)
                if not rec:
                    self._send_json({"error": "Inspection not found."}, 404)
                    return
                if not auth.can_view_inspection(user, rec):
                    self._send_json({"error": "Access denied for this area."}, 403)
                    return
                clen = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(clen).decode("utf-8")) if clen else {}
                status = (body.get("status") or "Pending Review").strip()
                if status not in ("Pending Review", "Dispatched", "Scheduled", "In Repair", "Resolved"):
                    self._send_json({"error": "Invalid authority status."}, 400)
                    return
                ok = db.add_authority_update(
                    insp_id,
                    status,
                    (body.get("assignee") or "").strip(),
                    (body.get("note") or "").strip(),
                )
                if not ok:
                    self._send_json({"error": "Inspection not found."}, 404)
                    return
                db.add_activity(user, "authority_update", insp_id[:8], f"{status} ({body.get('assignee') or 'unassigned'})")
                updated = db.get_inspection(insp_id, include_detections=True)
                updated["matched_officials"] = db.match_officials_for_inspection(updated)
                self._send_json(updated)
            except Exception as e:
                self._send_json({"error": str(e)}, 400)
            return

        self._send_json({"error": "Not found"}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if api_extensions.handle_delete(self, parsed.path):
            return
        m_user = re.fullmatch(r"/api/admin/users/(\d+)", parsed.path)
        if m_user:
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            uid = int(m_user.group(1))
            if uid == admin_user["id"]:
                self._send_json({"error": "You cannot delete your own admin account."}, 400)
                return
            target = db.get_user_by_id(uid)
            db.delete_user_sessions(uid)
            db.delete_user(uid)
            db.add_activity(admin_user, "user_deleted", target["email"] if target else str(uid), "Account deleted")
            self._send_json({"deleted": uid, "users": db.list_users()})
            return

        m_off = re.fullmatch(r"/api/officials/(\d+)", parsed.path)
        if m_off:
            admin_user = self._require_auth(("admin",), check_csrf=True)
            if not admin_user:
                return
            db.delete_official(int(m_off.group(1)))
            db.add_activity(admin_user, "official_deleted", m_off.group(1), "Removed area official")
            self._send_json({"deleted": int(m_off.group(1)), "officials": db.list_officials()})
            return

        m_insp = re.fullmatch(r"/api/inspections/([a-f0-9-]+)", parsed.path)
        if not m_insp:
            self._send_json({"error": "Not found"}, 404)
            return
        admin_user = self._require_auth(("admin",), check_csrf=True)
        if not admin_user:
            return
        insp_id = m_insp.group(1)
        rec = db.delete_inspection(insp_id)
        if not rec:
            self._send_json({"error": "Inspection not found"}, 404)
            return
        db.add_activity(admin_user, "delete_inspection", rec.get("filename", insp_id[:8]), f"Deleted inspection {insp_id[:8]}")
        for p in (rec.get("upload_path"), rec.get("pdf_report_path"), rec.get("csv_report_path")):
            if p and os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        res_dir = os.path.join(RESULT_DIR, insp_id)
        if os.path.isdir(res_dir):
            shutil.rmtree(res_dir, ignore_errors=True)
        self._send_json({"deleted": insp_id})


def run_server(host="127.0.0.1", port=8000):
    db.init_db()
    seeded = auth.seed_default_accounts()
    if seeded:
        print(f"Seeded default RBAC accounts: {', '.join(f'{r}={e}' for r, e in seeded)}")
    synced = email_service.sync_env_officials()
    if synced:
        print(f"Synced {synced} official(s) from .env into SQLite")
    server = ThreadingHTTPServer((host, port), RoadDamageHandler)
    print(f"Drone-Based Automated Road Damage Detection and Classification Web UI running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    run_server("127.0.0.1", port)
