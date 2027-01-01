import sys, os, subprocess, time, datetime, threading, queue, argparse

def _install(pkg, import_name=None):
    name = import_name or pkg.replace("-", "_").split("[")[0]
    try:
        __import__(name)
    except ImportError:
        args = [sys.executable, "-m", "pip", "install", pkg, "-q"]
        if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
            args.append("--break-system-packages")
        subprocess.check_call(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

for _p, _i in [("ultralytics", "ultralytics"), ("opencv-python", "cv2"),
               ("torch", "torch"), ("torchvision", "torchvision"),
               ("numpy", "numpy"), ("tqdm", "tqdm"), ("pillow", "PIL")]:
    _install(_p, _i)

import cv2, numpy as np
from tqdm import tqdm
import torch
from torchvision.models.segmentation import (
    lraspp_mobilenet_v3_large, LRASPP_MobileNet_V3_Large_Weights
)
try:
    from ultralytics import YOLO
    _YOLO_OK = True
except Exception:
    _YOLO_OK = False

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SCREENSHOTS_DIR = os.path.join(_SCRIPT_DIR, "screenshots")
os.makedirs(_SCREENSHOTS_DIR, exist_ok=True)

# ── COLORS (BGR) ──────────────────────────────────────────────────────────────
CLASS_COLORS = {
    "sky": (200, 160, 50), "road": (110, 25, 5), "sidewalk": (90, 40, 20),
    "vegetation": (15, 120, 15), "building": (80, 70, 60), "ground": (50, 50, 30),
    "pothole": (30, 30, 210),              # Red
    "longitudinal crack": (20, 130, 240),  # Orange
    "transverse crack": (235, 175, 25),    # Cyan / Sky Blue
    "alligator crack": (55, 195, 135),     # Olive / Yellow-Green
    "cone": (230, 210, 30),                # Cyan
    "aeroplane": (200, 200, 50), "bicycle": (100, 220, 255), "bird": (60, 200, 200),
    "boat": (200, 200, 100), "bottle": (180, 80, 180), "bus": (30, 160, 220),
    "car": (20, 190, 255), "cat": (200, 120, 200), "chair": (160, 160, 200),
    "cow": (80, 200, 120), "diningtable": (160, 200, 160), "dog": (200, 140, 100),
    "horse": (100, 160, 200), "motorbike": (50, 220, 255), "person": (170, 50, 240),
    "pottedplant": (30, 180, 60), "sheep": (140, 200, 140), "sofa": (200, 180, 120),
    "train": (80, 120, 220), "tvmonitor": (220, 200, 80),
    "truck": (10, 150, 230), "traffic light": (30, 30, 220), "stop sign": (20, 20, 200),
    "fire hydrant": (200, 100, 100), "motorcycle": (50, 220, 255),
}
DISTRESS_LABELS = {
    "pothole": "Pothole",
    "longitudinal crack": "Longitudinal Crack",
    "transverse crack": "Transverse Crack",
    "alligator crack": "Alligator Crack",
}
VOC_NAMES = ["__background__", "aeroplane", "bicycle", "bird", "boat", "bottle", "bus",
             "car", "cat", "chair", "cow", "diningtable", "dog", "horse", "motorbike", "person",
             "pottedplant", "sheep", "sofa", "train", "tvmonitor"]
_VOC_LUT = np.array([CLASS_COLORS.get(n, (130, 130, 130)) for n in VOC_NAMES], dtype=np.uint8)
SCENE_MAP = {0: "building", 1: "sky", 2: "road", 3: "sidewalk", 4: "vegetation", 5: "ground"}
_SCENE_LUT = np.array([CLASS_COLORS.get(SCENE_MAP[i], (130, 130, 130)) for i in range(6)], dtype=np.uint8)
KEEP_CLS = {"person", "car", "truck", "bus", "motorcycle", "bicycle",
            "traffic light", "stop sign", "fire hydrant", "dog", "cat"}

def _c(n):
    return CLASS_COLORS.get(n, (130, 130, 130))

def get_device():
    if torch.cuda.is_available():
        return torch.device("cuda"), torch.cuda.get_device_name(0)
    return torch.device("cpu"), "CPU"

# ── UNIT FORMATTING ───────────────────────────────────────────────────────────
def fmt_len(px, px_per_m=None):
    if px_per_m and px_per_m > 0:
        m = px / px_per_m
        if m >= 1.0:
            return f"{m:.2f}m"
        return f"{m * 100.0:.0f}cm"
    return f"{px:.0f}px"

def fmt_size(w_px, h_px, px_per_m=None):
    if px_per_m and px_per_m > 0:
        wm, hm = w_px / px_per_m, h_px / px_per_m
        if max(wm, hm) >= 1.0:
            return f"{wm:.2f}x{hm:.2f}m"
        return f"{wm * 100.0:.0f}x{hm * 100.0:.0f}cm"
    return f"{w_px:.0f}x{h_px:.0f}px"

def fmt_area(area_px, px_per_m=None):
    if px_per_m and px_per_m > 0:
        m2 = area_px / (px_per_m * px_per_m)
        if m2 >= 0.1:
            return f"{m2:.2f}m2"
        return f"{m2 * 10000.0:.0f}cm2"
    return f"{area_px:.0f}px2"

# ── ROAD & SCENE SEGMENTATION (no horizontal sky seam) ────────────────────────
def heuristic_scene(frame):
    """Returns (scene_lbl_uint8, road_mask_bool, is_drone_corridor)."""
    H, W = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h = hsv[:, :, 0].astype(np.float32)
    s = hsv[:, :, 1].astype(np.float32)
    v = hsv[:, :, 2].astype(np.float32)
    a = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)[:, :, 1].astype(np.float32)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

    sq = cv2.GaussianBlur(gray * gray, (15, 15), 0)
    mu = cv2.GaussianBlur(gray, (15, 15), 0)
    tex = np.sqrt(np.clip(sq - mu * mu, 0, None))

    # Vegetation mask (green foliage) + padded border mask for ground-level roads
    veg = (h >= 26) & (h <= 90) & (s >= 28) & (v >= 18) & (a < 125)
    veg_pad = cv2.dilate(veg.astype(np.uint8) * 255,
                         cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29))) > 0

    # Sky mask: only genuinely bright, low-texture sky pixels near the top
    top_weight = np.clip((0.45 - np.arange(H, dtype=np.float32) / H) / 0.15, 0, 1)[:, None]
    sky = (
        (top_weight > 0.2)
        & (~veg)
        & (tex < 12.0)
        & (((h >= 88) & (h <= 135) & (s >= 20) & (v >= 140)) | ((s < 28) & (v > 205)))
    )

    # Detect narrow vertical top-down drone road corridor
    col_smooth = ((s < 48) & (tex < 19) & (~veg)).astype(np.float32)
    col_score_s = cv2.GaussianBlur(col_smooth.mean(axis=0).reshape(1, -1), (21, 1), 0).ravel()
    peak = float(col_score_s.max())
    row_s_std = float(s.mean(axis=1).std())

    road_feat = ((s < 65) & (tex < 14.0) & (v > 65) & (v < 245) & (~veg)).astype(np.float32)
    top_f = road_feat[: H // 2].mean(axis=0)
    bot_f = road_feat[H // 2 :].mean(axis=0)
    strip_prof = cv2.GaussianBlur(np.minimum(top_f, bot_f).reshape(1, -1), (21, 1), 0).ravel()
    strip_peak = float(strip_prof.max())
    strip_med = float(np.median(strip_prof))

    is_drone = (peak >= 0.70) and (strip_peak >= 0.42) and (row_s_std < 12.0)

    road = np.zeros((H, W), dtype=bool)
    if is_drone:
        peak_x = int(np.argmax(strip_prof))
        thr = max(0.30, strip_med + 0.35 * (strip_peak - strip_med))
        corridor_cols = (strip_prof > thr).astype(np.uint8)
        n_c, lbl_c, st_c, _ = cv2.connectedComponentsWithStats(corridor_cols.reshape(1, -1))
        seg_id = int(lbl_c[0, peak_x])
        if seg_id > 0:
            x0 = int(st_c[seg_id, cv2.CC_STAT_LEFT])
            xw = int(st_c[seg_id, cv2.CC_STAT_WIDTH])
            pad = max(8, int(xw * 0.22))
            lx = max(0, x0 - pad)
            rx = min(W, x0 + xw + pad)
            cand = np.zeros((H, W), dtype=bool)
            cand[:, lx:rx] = True
            mud_ok = (s < 85) & (v > 95) & (tex < 19.0) & (~veg)
            row_road = cand & ((road_feat > 0.5) | mud_ok)
            ru8 = row_road.astype(np.uint8) * 255
            ru8 = cv2.morphologyEx(ru8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 25)))
            ru8 = cv2.morphologyEx(ru8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
            n_r, lbl_r, st_r, _ = cv2.connectedComponentsWithStats(ru8)
            if n_r > 1:
                best_r = 1 + int(np.argmax(st_r[1:, cv2.CC_STAT_AREA]))
                comp = (lbl_r == best_r).astype(np.uint8) * 255
                cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                filled = np.zeros((H, W), dtype=np.uint8)
                cv2.drawContours(filled, cnts, -1, 255, -1)
                road = filled > 0
                sky[:] = False
    else:
        road_cand = (~veg_pad) & (~sky) & (s < 90) & (v >= 28) & (v <= 240)
        road_cand[: int(H * 0.06), :] = False
        ru8 = road_cand.astype(np.uint8) * 255
        ru8 = cv2.morphologyEx(ru8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)))
        ru8 = cv2.morphologyEx(ru8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
        n_r, lbl_r, st_r, _ = cv2.connectedComponentsWithStats(ru8)
        if n_r > 1:
            for i in range(1, n_r):
                area = st_r[i, cv2.CC_STAT_AREA]
                y_bot = st_r[i, cv2.CC_STAT_TOP] + st_r[i, cv2.CC_STAT_HEIGHT]
                if area > H * W * 0.04 and y_bot > H * 0.55:
                    comp = (lbl_r == i).astype(np.uint8) * 255
                    cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    cv2.drawContours(comp, cnts, -1, 255, -1)
                    road |= comp > 0

    lbl = np.zeros((H, W), np.uint8)
    if is_drone:
        lbl[:] = 5  # terrain/ground
        lbl[veg] = 4
        lbl[road] = 2
    else:
        lbl[:] = 0
        lbl[sky] = 1
        lbl[veg] = 4
        lbl[road] = 2
        gr = (~road) & (~veg) & (~sky) & (h >= 8) & (h <= 38) & (s >= 22) & (v >= 28)
        lbl[gr] = 5
    return lbl, road, is_drone

# ── POTHOLE DETECTOR (dark asphalt holes + muddy/water-filled potholes) ───────
def detect_potholes(frame, road_mask, is_drone):
    H, W = frame.shape[:2]
    if not np.any(road_mask):
        return []

    erode_k = 9 if is_drone else 35
    roi = cv2.erode(road_mask.astype(np.uint8) * 255,
                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode_k, erode_k))) > 0
    if not is_drone:
        roi[: int(H * 0.14), :] = False
        roi[:, : int(W * 0.03)] = False
        roi[:, int(W * 0.97) :] = False
    if roi.sum() < 500:
        return []

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB).astype(np.float32)
    L_ch = lab[:, :, 0]
    b_ch = lab[:, :, 2]

    sq = cv2.GaussianBlur(gray * gray, (13, 13), 0)
    mu = cv2.GaussianBlur(gray, (13, 13), 0)
    lstd = np.sqrt(np.clip(sq - mu * mu, 0, None))

    road_L = L_ch[roi]
    road_b = b_ch[roi]
    road_std = lstd[roi]
    med_L = float(np.median(road_L))
    med_b = float(np.median(road_b))
    med_std = float(np.median(road_std))

    k_bg = 61 if is_drone else 75
    bg_L = cv2.GaussianBlur(L_ch, (k_bg, k_bg), 0)
    bg_b = cv2.GaussianBlur(b_ch, (k_bg, k_bg), 0)

    if is_drone:
        mud_bright = ((L_ch - bg_L) > 8.0) | ((L_ch - med_L) > 16.0)
        mud_color = ((b_ch - bg_b) > 2.5) | ((b_ch - med_b) > 5.0)
        mud_smooth = lstd < max(12.5, med_std * 1.15)
        dark_puddle = ((bg_L - L_ch) > 16.0) & (lstd < max(11.0, med_std * 0.95))
        cand = (roi & ((mud_bright & (mud_color | mud_smooth)) | dark_puddle)).astype(np.uint8) * 255
        cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        # Keep closing small so distinct potholes stay separated
        cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        min_area = 280
        max_area = int(H * W * 0.08)
        min_dim = 16
    else:
        dark_hole = ((bg_L - L_ch) > 28) & (lstd > 14.0) & ((med_L - L_ch) > 25)
        puddle = ((L_ch - bg_L) > 22) & ((b_ch - bg_b) > 6.5) & (lstd < max(10.0, med_std * 0.65))
        cand = (roi & (dark_hole | puddle)).astype(np.uint8) * 255
        cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
        cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        min_area = 800
        max_area = int(H * W * 0.12)
        min_dim = 26

    n, labels, stats, _ = cv2.connectedComponentsWithStats(cand)
    detections = []
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if not (min_area <= area <= max_area):
            continue
        x = int(stats[i, cv2.CC_STAT_LEFT])
        y = int(stats[i, cv2.CC_STAT_TOP])
        w = int(stats[i, cv2.CC_STAT_WIDTH])
        h = int(stats[i, cv2.CC_STAT_HEIGHT])
        if w < min_dim or h < min_dim:
            continue
        aspect = max(w, h) / max(min(w, h), 1)
        if aspect > 3.6:
            continue
        extent = area / max(w * h, 1)
        if extent < 0.34:
            continue
        comp_mask = labels == i
        mu8 = comp_mask.astype(np.uint8) * 255
        ring = (cv2.dilate(mu8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))) > 0) & (~comp_mask) & roi
        if ring.sum() < 25:
            continue
        dL = float(L_ch[comp_mask].mean() - L_ch[ring].mean())
        db = float(b_ch[comp_mask].mean() - b_ch[ring].mean())
        if is_drone:
            if not (abs(dL) > 10.5 or (abs(dL) > 6.5 and abs(db) > 3.5)):
                continue
        else:
            if not (dL < -24.0 or (dL > 18.0 and db > 5.5)):
                continue

        cnts, _ = cv2.findContours(mu8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        rect = cv2.minAreaRect(max(cnts, key=cv2.contourArea))
        major = float(max(rect[1]))
        minor = float(min(rect[1]))
        detections.append({
            "type": "pothole",
            "bbox": (x, y, w, h),
            "area_px": area,
            "length_px": major,
            "width_px": minor,
            "mask": comp_mask,
        })
    return detections

# ── CRACK DETECTOR & CLASSIFIER (Longitudinal / Transverse / Alligator) ───────
def detect_cracks(frame, road_mask, pothole_mask, is_drone):
    H, W = frame.shape[:2]
    if not np.any(road_mask):
        return []

    erode_k = 33 if is_drone else 29
    roi = cv2.erode(road_mask.astype(np.uint8) * 255,
                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode_k, erode_k))) > 0
    if pothole_mask is not None and np.any(pothole_mask):
        ph_dil = cv2.dilate(pothole_mask.astype(np.uint8) * 255,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
        roi = roi & (~ph_dil)
    if roi.sum() < 1500:
        return []

    if not is_drone:
        roi[: int(H * 0.16), :] = False

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(gray)
    bh_small = cv2.morphologyEx(clahe, cv2.MORPH_BLACKHAT,
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    bh_med = cv2.morphologyEx(clahe, cv2.MORPH_BLACKHAT,
                              cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    bh = cv2.max(bh_small, bh_med)

    vals = bh[roi]
    thr = max(48.0 if is_drone else 34.0, float(np.percentile(vals, 93 if is_drone else 88)))
    crack_bin = (bh > thr) & roi

    c_u8 = crack_bin.astype(np.uint8) * 255
    n0, l0, s0, _ = cv2.connectedComponentsWithStats(c_u8)
    clean = np.zeros_like(c_u8)
    min_speck = 25 if is_drone else 30
    for i in range(1, n0):
        if s0[i, cv2.CC_STAT_AREA] >= min_speck:
            clean[l0 == i] = 255

    dens = cv2.GaussianBlur((clean > 0).astype(np.float32), (61, 61), 0)
    gx = np.abs(cv2.Sobel(clean.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(clean.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    gx_s = cv2.GaussianBlur(gx, (61, 61), 0)
    gy_s = cv2.GaussianBlur(gy, (61, 61), 0)
    orient_ratio = np.minimum(gx_s, gy_s) / (np.maximum(gx_s, gy_s) + 1e-3)

    detections = []
    used_mask = np.zeros((H, W), dtype=bool)

    # 1. ALLIGATOR CRACK (dense multi-directional crack network)
    allig_thr = 0.12 if is_drone else 0.075
    allig_zone = (dens > allig_thr) & (orient_ratio > 0.42) & roi
    az_u8 = allig_zone.astype(np.uint8) * 255
    az_u8 = cv2.morphologyEx(az_u8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (39, 39)))
    az_u8 = cv2.morphologyEx(az_u8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    na, la, sa, _ = cv2.connectedComponentsWithStats(az_u8)
    for i in range(1, na):
        area = int(sa[i, cv2.CC_STAT_AREA])
        if area < (4500 if is_drone else 15000):
            continue
        x = int(sa[i, cv2.CC_STAT_LEFT])
        y = int(sa[i, cv2.CC_STAT_TOP])
        w = int(sa[i, cv2.CC_STAT_WIDTH])
        h = int(sa[i, cv2.CC_STAT_HEIGHT])
        reg = la == i
        crack_px = int((clean[reg] > 0).sum())
        # Approximate total crack network length (crack pixel area / nominal ~3px stroke width)
        est_len = float(crack_px) / 3.0
        used_mask |= reg
        detections.append({
            "type": "alligator crack",
            "bbox": (x, y, w, h),
            "area_px": area,
            "length_px": est_len,
            "width_px": float(min(w, h)),
            "mask": (clean > 0) & reg,
        })

    # 2. LINEAR CRACKS (Longitudinal / Transverse)
    rem = clean.copy()
    rem[used_mask] = 0
    rem_bridge = cv2.morphologyEx(rem, cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    nl, ll, sl, _ = cv2.connectedComponentsWithStats(rem_bridge)
    min_len = 70.0 if is_drone else 85.0
    for i in range(1, nl):
        area = int(sl[i, cv2.CC_STAT_AREA])
        if area < (180 if is_drone else 220):
            continue
        x = int(sl[i, cv2.CC_STAT_LEFT])
        y = int(sl[i, cv2.CC_STAT_TOP])
        w = int(sl[i, cv2.CC_STAT_WIDTH])
        h = int(sl[i, cv2.CC_STAT_HEIGHT])
        comp = ll == i
        comp_u8 = comp.astype(np.uint8) * 255
        cnts, _ = cv2.findContours(comp_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        c = max(cnts, key=cv2.contourArea)
        rect = cv2.minAreaRect(c)
        rw, rh = rect[1]
        major = max(rw, rh)
        minor = max(min(rw, rh), 1.0)
        if major < min_len or (major / minor) < 2.5:
            continue
        pts = c.reshape(-1, 2).astype(np.float32)
        mean = pts.mean(axis=0)
        cov = np.cov((pts - mean).T)
        eigvals, eigvecs = np.linalg.eigh(cov)
        vx, vy = eigvecs[:, np.argmax(eigvals)]
        angle_deg = abs(np.degrees(np.arctan2(vy, vx)))
        if angle_deg > 90:
            angle_deg = 180 - angle_deg
        if angle_deg >= 52:
            ctype = "longitudinal crack"
        elif angle_deg <= 38:
            ctype = "transverse crack"
        else:
            ctype = "longitudinal crack" if h >= w else "transverse crack"
        est_len = max(major, float(cv2.arcLength(c, True)) * 0.45)
        detections.append({
            "type": ctype,
            "bbox": (x, y, w, h),
            "area_px": int((rem[comp] > 0).sum()),
            "length_px": est_len,
            "width_px": float(minor),
            "mask": (rem > 0) & comp,
        })

    return detections

# ── CONE DETECTOR ─────────────────────────────────────────────────────────────
def detect_cones(frame, scene_lbl):
    H, W = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lo1 = np.array([0, 140, 140]); hi1 = np.array([16, 255, 255])
    lo2 = np.array([168, 140, 140]); hi2 = np.array([180, 255, 255])
    orange = cv2.inRange(hsv, lo1, hi1) | cv2.inRange(hsv, lo2, hi2)
    valid = np.zeros((H, W), bool)
    valid[int(H * 0.25):, :] = True
    valid &= (scene_lbl != 1) & (scene_lbl != 4)
    orange[~valid] = 0
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 7))
    orange = cv2.morphologyEx(orange, cv2.MORPH_CLOSE, k)
    orange = cv2.morphologyEx(orange, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4, 4)))
    n, lim, stats, _ = cv2.connectedComponentsWithStats(orange)
    mask = np.zeros((H, W), bool)
    for lbl in range(1, n):
        area = stats[lbl, cv2.CC_STAT_AREA]
        bw = stats[lbl, cv2.CC_STAT_WIDTH]
        bh_ = stats[lbl, cv2.CC_STAT_HEIGHT]
        if not (60 < area < int(H * W * 0.025)) or bw == 0:
            continue
        if (bh_ / bw) < 0.6:
            continue
        mask[lim == lbl] = True
    return mask

# ── LRASPP SEGMENTER ──────────────────────────────────────────────────────────
class SceneSegmenter:
    SZ = 384
    def __init__(self, device):
        self.device = device
        print("  [SEG] Loading LRASPP-MobileNetV3 ...")
        w = LRASPP_MobileNet_V3_Large_Weights.DEFAULT
        self.model = lraspp_mobilenet_v3_large(weights=w).eval().to(device)
        if device.type == "cuda":
            self.model = self.model.half()
        self.tfm = w.transforms()
        print("  [SEG] Ready")

    @torch.no_grad()
    def predict(self, rgb, oh, ow):
        from PIL import Image
        pil = Image.fromarray(cv2.resize(rgb, (self.SZ, self.SZ)))
        inp = self.tfm(pil).unsqueeze(0).to(self.device)
        if self.device.type == "cuda":
            inp = inp.half()
        pred = self.model(inp)["out"].argmax(1).squeeze().cpu().numpy().astype(np.uint8)
        return cv2.resize(pred, (ow, oh), interpolation=cv2.INTER_NEAREST)

# ── YOLO ──────────────────────────────────────────────────────────────────────
class YOLOSegmenter:
    SZ = 448
    def __init__(self, device):
        if not _YOLO_OK:
            self.model = None
            return
        model_path = os.path.join(_SCRIPT_DIR, "yolov8n-seg.pt")
        if not os.path.isfile(model_path):
            model_path = "yolov8n-seg.pt"
        print("  [YOLO] Loading yolov8n-seg.pt ...")
        self.model = YOLO(model_path)
        if str(device) == "cuda":
            self.model.to("cuda")
        print("  [YOLO] Ready")

    def predict(self, frame):
        if self.model is None:
            return None
        kw = {"verbose": False, "imgsz": self.SZ, "conf": 0.48, "iou": 0.45}
        if torch.cuda.is_available():
            kw["half"] = True
        return self.model(frame, **kw)[0]

# ── ASYNC ─────────────────────────────────────────────────────────────────────
class AsyncInference:
    def __init__(self, seg, yolo):
        self.seg = seg
        self.yolo = yolo
        self._q = queue.Queue(maxsize=1)
        self._out = None
        self._lk = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()

    def push(self, f, H, W):
        try:
            self._q.put_nowait((f.copy(), H, W))
        except queue.Full:
            pass

    def get(self):
        with self._lk:
            return self._out

    def _worker(self):
        while True:
            f, H, W = self._q.get()
            t0 = time.perf_counter()
            dl = self.seg.predict(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), H, W)
            yo = self.yolo.predict(f)
            ms = (time.perf_counter() - t0) * 1000
            with self._lk:
                self._out = (dl, yo, ms)

# ── COMPOSITE & REFERENCE-STYLE ANNOTATIONS ───────────────────────────────────
def build_layers(H, W, scene, dl, yr, detections, cones):
    col = np.zeros((H, W, 3), np.float32)
    alp = np.zeros((H, W), np.float32)
    edg = np.zeros((H, W, 3), np.float32)
    names = set()

    # 1. Subtle scene tint (no harsh seam!)
    col[:] = _SCENE_LUT[scene].astype(np.float32)
    alp[:] = 0.20
    for k, v in SCENE_MAP.items():
        if np.any(scene == k):
            names.add(v)

    # 2. LRASPP VOC objects
    obj = dl > 0
    if np.any(obj):
        dc = _VOC_LUT[dl]
        col[obj] = dc[obj].astype(np.float32)
        alp[obj] = 0.50
        for i in range(1, len(VOC_NAMES)):
            if np.any(dl == i):
                names.add(VOC_NAMES[i])
        m8 = obj.astype(np.uint8) * 255
        edg[cv2.morphologyEx(m8, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0] = [80, 230, 255]

    # 3. Road distress masks (Pothole + Longitudinal/Transverse/Alligator cracks)
    for d in detections:
        dtype = d["type"]
        m = d["mask"]
        if not np.any(m):
            continue
        c_arr = np.array(_c(dtype), np.float32)
        col[m] = c_arr
        alp[m] = 0.48 if dtype == "pothole" else 0.58
        names.add(dtype)

    # 4. Cones
    if np.any(cones):
        col[cones] = np.array([230, 210, 30], np.float32)
        alp[cones] = 0.80
        names.add("cone")
        m8 = cones.astype(np.uint8) * 255
        edg[cv2.morphologyEx(m8, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0] = [255, 220, 0]

    # 5. YOLO road objects
    if yr is not None and yr.masks is not None:
        for i in range(len(yr.masks.data)):
            cn = yr.names.get(int(yr.boxes.cls[i]), "object")
            if cn not in KEEP_CLS:
                continue
            cf = float(yr.boxes.conf[i])
            bm = cv2.resize(yr.masks.data[i].cpu().numpy(), (W, H),
                            interpolation=cv2.INTER_LINEAR) > 0.45
            if not np.any(bm):
                continue
            col[bm] = np.array(_c(cn), np.float32)
            alp[bm] = min(0.84, 0.58 + cf * 0.20)
            names.add(cn)
            m8 = bm.astype(np.uint8) * 255
            edg[cv2.morphologyEx(m8, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0] = [50, 255, 210]

    return col, alp, edg, names

def composite(frame, col, alp, edg):
    out = frame.astype(np.float32)
    a3 = alp[:, :, np.newaxis]
    return np.clip(out * (1 - a3) + col * a3 + edg * 0.65, 0, 255).astype(np.uint8)

def _rects_overlap(r1, r2):
    return not (r1[2] <= r2[0] or r1[0] >= r2[2] or r1[3] <= r2[1] or r1[1] >= r2[3])

def draw_distress_boxes(img, detections, px_per_m=None):
    """Draw colored bounding boxes + non-overlapping pill labels with size/length measurements."""
    H, W = img.shape[:2]
    placed = []
    # Keep top-right legend region free of label badges
    legend_rect = (W - 200, 38, W, 240)
    placed.append(legend_rect)

    ordered = sorted(
        detections,
        key=lambda d: (-d["area_px"] if d["type"] == "alligator crack" else d["bbox"][1]),
    )
    for d in ordered:
        t = d["type"]
        col = _c(t)
        label = DISTRESS_LABELS[t]
        x, y, w, h = d["bbox"]
        cv2.rectangle(img, (x, y), (x + w, y + h), col, 2, cv2.LINE_AA)

        if t == "pothole":
            txt = f"{label} {fmt_size(w, h, px_per_m)} ({fmt_area(d['area_px'], px_per_m)})"
        elif t == "alligator crack":
            txt = f"{label} {fmt_size(w, h, px_per_m)} L:{fmt_len(d['length_px'], px_per_m)}"
        else:
            txt = f"{label} L:{fmt_len(d['length_px'], px_per_m)}"

        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_DUPLEX, 0.43, 1)
        bw = tw + 8
        bh = th + 6

        cands = [
            (x, y - bh - 2),
            (x + w + 4, y),
            (x - bw - 4, y),
            (x + 2, y + 2),
            (x, y + h + 2),
        ]
        bx, by = cands[0]
        for cx, cy in cands:
            cx = max(2, min(cx, W - bw - 2))
            cy = max(40, min(cy, H - bh - 30))
            crect = (cx, cy, cx + bw, cy + bh)
            if not any(_rects_overlap(crect, r) for r in placed):
                bx, by = cx, cy
                placed.append(crect)
                break
        else:
            bx = max(2, min(bx, W - bw - 2))
            by = max(40, min(by, H - bh - 30))
            placed.append((bx, by, bx + bw, by + bh))

        cv2.rectangle(img, (bx, by), (bx + bw, by + bh), col, -1)
        cv2.putText(img, txt, (bx + 4, by + th + 2), cv2.FONT_HERSHEY_DUPLEX, 0.43,
                    (255, 255, 255), 1, cv2.LINE_AA)

# ── HUD ───────────────────────────────────────────────────────────────────────
FM = cv2.FONT_HERSHEY_DUPLEX
def _t(img, txt, pos, sc, col, th=1, sh=True):
    x, y = pos
    if sh:
        cv2.putText(img, txt, (x + 1, y + 1), FM, sc, (0, 0, 0), th + 1, cv2.LINE_AA)
    cv2.putText(img, txt, (x, y), FM, sc, col, th, cv2.LINE_AA)

def hud(frame, fps, fi, tot, ms, dev, names, ts, counts, px_per_m=None):
    H, W = frame.shape[:2]
    ov = frame.copy()
    cv2.rectangle(ov, (0, 0), (W, 36), (8, 8, 8), -1)
    cv2.addWeighted(ov, 0.72, frame, 0.28, 0, frame)
    cv2.line(frame, (0, 36), (W, 36), (0, 200, 255), 1)
    _t(frame, f"FPS {fps:4.1f}", (10, 24), 0.50, (60, 255, 60))
    _t(frame, f"INF {ms:.0f}ms", (110, 24), 0.48, (200, 200, 200))

    # Compact distress counters
    ph_n = counts.get("pothole", 0)
    lc_n = counts.get("longitudinal crack", 0)
    tc_n = counts.get("transverse crack", 0)
    ac_n = counts.get("alligator crack", 0)
    summary = f"PH:{ph_n}  LC:{lc_n}  TC:{tc_n}  AC:{ac_n}"
    _t(frame, summary, (225, 24), 0.46, (240, 240, 240))

    scale_txt = f"CAL:{px_per_m:.0f}px/m" if (px_per_m and px_per_m > 0) else "UNIT:px"
    _t(frame, f"{scale_txt} | {dev}", (W - 210, 24), 0.43, (255, 190, 50))

    y0 = H - 26
    ov2 = frame.copy()
    cv2.rectangle(ov2, (0, y0), (W, H), (8, 8, 8), -1)
    cv2.addWeighted(ov2, 0.72, frame, 0.28, 0, frame)
    cv2.line(frame, (0, y0), (W, y0), (0, 200, 255), 1)
    if tot > 0:
        pw = int((fi / max(tot, 1)) * (W - 20))
        cv2.rectangle(frame, (10, y0 + 4), (10 + pw, y0 + 8), (0, 210, 255), -1)
    cv2.rectangle(frame, (10, y0 + 4), (W - 10, y0 + 8), (45, 45, 45), 1)
    _t(frame, f"{fi:05d}/{tot:05d}", (12, y0 + 20), 0.38, (150, 150, 150))
    _t(frame, ts, (W - 105, y0 + 20), 0.38, (120, 120, 120))

    if names:
        nms = sorted(names)[:16]
        lh = 19
        x0 = W - 188
        yt = 44
        ph2 = 5 * 2 + len(nms) * lh
        ov3 = frame.copy()
        cv2.rectangle(ov3, (x0 - 5, yt), (W - 5, yt + ph2), (10, 10, 10), -1)
        cv2.addWeighted(ov3, 0.70, frame, 0.30, 0, frame)
        cv2.rectangle(frame, (x0 - 5, yt), (W - 5, yt + ph2), (0, 175, 195), 1)
        for i, nm in enumerate(nms):
            cy = yt + 5 + i * lh + 12
            c = _c(nm)
            cv2.rectangle(frame, (x0, cy - 8), (x0 + 11, cy + 2), c, -1)
            cv2.rectangle(frame, (x0, cy - 8), (x0 + 11, cy + 2), (210, 210, 210), 1)
            _t(frame, nm[:22], (x0 + 15, cy), 0.34, (205, 205, 205), sh=False)

# ── PROCESSOR ─────────────────────────────────────────────────────────────────
class Processor:
    def __init__(self, source, interval=4, output="output_segmented.mp4",
                 px_per_m=None, headless=False):
        self.source = source
        self.interval = max(1, int(interval))
        self.output = output
        self.px_per_m = px_per_m
        self.headless = headless
        self.device, self.dlabel = get_device()
        print(f"  [DEVICE] {self.dlabel}")
        if self.px_per_m:
            print(f"  [SCALE]  {self.px_per_m:.2f} px/m (reporting m/cm)")
        else:
            print("  [SCALE]  uncalibrated (reporting px/px2; pass --px-per-m for m/cm)")
        self.seg = SceneSegmenter(self.device)
        self.yolo = YOLOSegmenter(self.device)
        self.ai = AsyncInference(self.seg, self.yolo)

    def run(self):
        src = self.source
        webcam = src in ("0", "1", "2") or src == 0
        cap = cv2.VideoCapture(int(src) if webcam else src)
        if not cap.isOpened():
            print(f"Cannot open {src}")
            sys.exit(1)
        tot = 0 if webcam else int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps_in = cap.get(cv2.CAP_PROP_FPS) or 30
        scale = min(1.0, 1280 / max(int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), 1))
        W = int(int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) * scale)
        H = int(int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) * scale)

        writer = cv2.VideoWriter(self.output, cv2.VideoWriter_fourcc(*"mp4v"), fps_in, (W, H))
        print(f"  [INFO] {W}x{H} | {fps_in:.0f}fps | {tot} frames -> {self.output}")
        if not self.headless:
            print("  Q=quit  P=pause  S=screenshot\n")
            win = "Drone-Based Automated Road Damage Detection and Classification"
            cv2.namedWindow(win, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(win, W, H)

        bar = tqdm(total=tot or None, desc="  Processing", unit="frame", dynamic_ncols=True)
        tp = time.time()
        fps_s = 0.0
        fi = 0
        ms = 0.0
        paused = False
        dl_lbl = np.zeros((H, W), np.uint8)
        yr = None

        cx, cy = W / 2, H / 2
        Y, X = np.ogrid[:H, :W]
        vig = np.clip(1.0 - np.sqrt(((X - cx) / cx) ** 2 + ((Y - cy) / cy) ** 2) * 0.12, 0.88, 1.0).astype(np.float32)

        while True:
            if paused and not self.headless:
                k = cv2.waitKey(30) & 0xFF
                if k in (ord("q"), 27):
                    break
                if k == ord("p"):
                    paused = False
                continue

            ret, raw = cap.read()
            if not ret:
                break
            frame = cv2.resize(raw, (W, H)) if scale < 1.0 else raw.copy()

            if fi % self.interval == 0:
                self.ai.push(frame, H, W)
            res = self.ai.get()
            if res:
                dl_lbl, yr, ms = res

            scene, road_mask, is_drone = heuristic_scene(frame)
            potholes = detect_potholes(frame, road_mask, is_drone)
            ph_mask = np.zeros((H, W), dtype=bool)
            for d in potholes:
                ph_mask |= d["mask"]
            cracks = detect_cracks(frame, road_mask, ph_mask, is_drone)
            detections = potholes + cracks
            cones = detect_cones(frame, scene)

            col, alp, edg, names = build_layers(H, W, scene, dl_lbl, yr, detections, cones)
            out = composite(frame, col, alp, edg)
            out = np.clip(out.astype(np.float32) * vig[:, :, np.newaxis], 0, 255).astype(np.uint8)

            draw_distress_boxes(out, detections, self.px_per_m)

            counts = {}
            for d in detections:
                counts[d["type"]] = counts.get(d["type"], 0) + 1

            tn = time.time()
            fps_s = 0.88 * fps_s + 0.12 / max(tn - tp, 1e-6)
            tp = tn
            hud(out, fps_s, fi, tot, ms, self.dlabel, names,
                datetime.datetime.now().strftime("%H:%M:%S"), counts, self.px_per_m)

            writer.write(out)
            fi += 1
            bar.update(1)

            if not self.headless:
                cv2.imshow(win, out)
                k = cv2.waitKey(1) & 0xFF
                if k in (ord("q"), 27):
                    break
                elif k == ord("p"):
                    paused = True
                elif k == ord("s"):
                    sp = os.path.join(_SCREENSHOTS_DIR,
                                      f"shot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.jpg")
                    cv2.imwrite(sp, out)
                    print(f"\n  [SHOT] {sp}")

        bar.close()
        cap.release()
        writer.release()
        if not self.headless:
            cv2.destroyAllWindows()
        print(f"\n  [DONE] {fi} frames -> {self.output}\n")

def main():
    parser = argparse.ArgumentParser(
        description="Drone-Based Automated Road Damage Detection and Classification"
    )
    parser.add_argument("source", help='Video path (e.g. "road.mp4 (2).mp4") or webcam index (0)')
    parser.add_argument("interval", nargs="?", type=int, default=4,
                        help="Run async LRASPP+YOLO every N frames (default: 4)")
    parser.add_argument("-o", "--output", default="output_segmented.mp4",
                        help="Output video path (default: output_segmented.mp4)")
    parser.add_argument("--px-per-m", type=float, default=None,
                        help="Optional calibration scale in pixels per meter to display cm/m")
    parser.add_argument("--headless", action="store_true",
                        help="Disable OpenCV preview window")
    args = parser.parse_args()
    Processor(args.source, args.interval, args.output, args.px_per_m, args.headless).run()

if __name__ == "__main__":
    main()
