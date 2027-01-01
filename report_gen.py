import csv
import os
import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from PIL import Image


DAMAGE_ORDER = [
    ("pothole", "Pothole", "#d21e1e"),
    ("longitudinal crack", "Longitudinal Crack", "#f08214"),
    ("transverse crack", "Transverse Crack", "#19afeB"),
    ("alligator crack", "Alligator Crack", "#87c337"),
]


def compute_severity(potholes, longitudinal, transverse, alligator):
    score = potholes * 3 + alligator * 4 + longitudinal * 1.5 + transverse * 1.5
    if score >= 18 or alligator >= 2 or potholes >= 6:
        return "Critical"
    if score >= 9 or alligator >= 1 or potholes >= 3:
        return "High"
    if score >= 3 or (potholes + longitudinal + transverse) >= 2:
        return "Moderate"
    return "Low"


def generate_csv_report(inspection, detections, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["# Drone-Based Automated Road Damage Detection and Classification"])
        w.writerow(["Inspection ID", inspection["id"]])
        w.writerow(["Filename", inspection["filename"]])
        w.writerow(["Media Type", inspection["media_type"]])
        w.writerow(["Road Name", inspection.get("road_name", "")])
        w.writerow(["Location", inspection.get("location", "")])
        w.writerow(["Calibration (px/m)", inspection.get("px_per_m") or "Uncalibrated (px)"])
        w.writerow(["Severity", inspection.get("severity", "Low")])
        w.writerow(["Authority Status", inspection.get("authority_status", "Pending Review")])
        w.writerow(["Created At", inspection.get("created_at", "")])
        w.writerow([
            "Summary Counts",
            f"Pothole={inspection.get('pothole_count', 0)}",
            f"Longitudinal={inspection.get('longitudinal_count', 0)}",
            f"Transverse={inspection.get('transverse_count', 0)}",
            f"Alligator={inspection.get('alligator_count', 0)}",
        ])
        w.writerow([])
        w.writerow([
            "Detection #", "Frame", "Damage Type", "BBox X", "BBox Y", "BBox W", "BBox H",
            "Size", "Length", "Area", "Area (px2)", "Length (px)", "Width (px)"
        ])
        for idx, d in enumerate(detections, start=1):
            w.writerow([
                idx,
                d["frame_idx"],
                d["damage_type"].title(),
                d["bbox_x"],
                d["bbox_y"],
                d["bbox_w"],
                d["bbox_h"],
                d["size_display"],
                d["length_display"],
                d["area_display"],
                f"{d['area_px']:.1f}",
                f"{d['length_px']:.1f}",
                f"{d['width_px']:.1f}",
            ])
    return out_path


def generate_pdf_report(inspection, detections, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    counts = {
        "pothole": int(inspection.get("pothole_count", 0)),
        "longitudinal crack": int(inspection.get("longitudinal_count", 0)),
        "transverse crack": int(inspection.get("transverse_count", 0)),
        "alligator crack": int(inspection.get("alligator_count", 0)),
    }
    sev = inspection.get("severity", "Low")
    sev_color = {
        "Critical": "#b91c1c",
        "High": "#c2410c",
        "Moderate": "#b45309",
        "Low": "#15803d",
    }.get(sev, "#334155")

    unit_note = (
        f"Calibrated: {inspection['px_per_m']:.2f} px/m (cm / m)"
        if inspection.get("px_per_m")
        else "Uncalibrated (exact pixel units: px / px²)"
    )

    with PdfPages(out_path) as pdf:
        # ── PAGE 1: Executive Summary + Visual Comparison + Distribution Chart ──
        fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")  # A4 portrait

        # Header banner
        hdr_ax = fig.add_axes([0.04, 0.905, 0.92, 0.068])
        hdr_ax.set_axis_off()
        hdr_ax.add_patch(Rectangle((0, 0), 1, 1, transform=hdr_ax.transAxes,
                                   facecolor="#0b3d7a", edgecolor="none"))
        hdr_ax.text(0.03, 0.62, "ROAD DAMAGE INSPECTION REPORT",
                    color="white", fontsize=14, fontweight="bold", va="center")
        hdr_ax.text(0.03, 0.25, "Drone-Based Automated Road Damage Detection and Classification",
                    color="#dbeafe", fontsize=8.5, va="center")
        hdr_ax.text(0.97, 0.62, f"SEVERITY: {sev.upper()}",
                    color="white", fontsize=9.5, fontweight="bold", ha="right", va="center",
                    bbox=dict(boxstyle="round,pad=0.35", facecolor=sev_color, edgecolor="none"))
        hdr_ax.text(0.97, 0.25, f"ID: {inspection['id'][:12]}",
                    color="#bfdbfe", fontsize=8, ha="right", va="center")

        # Metadata box
        meta_ax = fig.add_axes([0.04, 0.775, 0.92, 0.115])
        meta_ax.set_axis_off()
        meta_ax.add_patch(Rectangle((0, 0), 1, 1, facecolor="#f8fafc",
                                    edgecolor="#cbd5e1", linewidth=0.9))
        left_lines = [
            f"Source File:  {inspection['filename']} ({inspection['media_type'].upper()})",
            f"Road Name:    {inspection.get('road_name') or 'Not specified'}",
            f"Location:     {inspection.get('location') or 'Not specified'}",
            f"Scale Mode:   {unit_note}",
        ]
        right_lines = [
            f"Resolution:   {inspection.get('width', 0)} x {inspection.get('height', 0)} px",
            f"Frames:       {inspection.get('processed_frames', 0)} analyzed / {inspection.get('total_frames', 1)} total",
            f"View Mode:    {'Top-Down Drone Corridor' if inspection.get('is_drone') else 'Ground-Level Road'}",
            f"Authority:    {inspection.get('authority_status', 'Pending Review')}",
        ]
        for i, line in enumerate(left_lines):
            meta_ax.text(0.025, 0.80 - i * 0.21, line, fontsize=8.3, color="#1e293b", va="center")
        for i, line in enumerate(right_lines):
            meta_ax.text(0.53, 0.80 - i * 0.21, line, fontsize=8.3, color="#1e293b", va="center")

        # Summary metric cards
        card_w = 0.215
        gap = 0.02
        for idx, (key, label, col) in enumerate(DAMAGE_ORDER):
            cx = 0.04 + idx * (card_w + gap)
            cax = fig.add_axes([cx, 0.68, card_w, 0.075])
            cax.set_axis_off()
            cax.add_patch(Rectangle((0, 0), 1, 1, facecolor="#ffffff",
                                    edgecolor=col, linewidth=1.6))
            cax.add_patch(Rectangle((0, 0.82), 1, 0.18, facecolor=col, edgecolor="none"))
            cax.text(0.5, 0.50, str(counts[key]), fontsize=19, fontweight="bold",
                     color="#0f172a", ha="center", va="center")
            cax.text(0.5, 0.18, label, fontsize=7.8, fontweight="bold",
                     color="#334155", ha="center", va="center")

        # Annotated vs Original image preview
        orig_p = inspection.get("original_preview_path") or ""
        ann_p = inspection.get("annotated_preview_path") or ""
        if os.path.exists(orig_p) and os.path.exists(ann_p):
            ax_o = fig.add_axes([0.04, 0.405, 0.445, 0.245])
            ax_o.imshow(Image.open(orig_p).convert("RGB"))
            ax_o.set_title("Original Input Frame", fontsize=9, fontweight="bold", color="#1e293b", pad=5)
            ax_o.axis("off")

            ax_a = fig.add_axes([0.515, 0.405, 0.445, 0.245])
            ax_a.imshow(Image.open(ann_p).convert("RGB"))
            ax_a.set_title("Detected Damage & Measurements", fontsize=9, fontweight="bold", color="#0b3d7a", pad=5)
            ax_a.axis("off")
        elif os.path.exists(ann_p):
            ax_a = fig.add_axes([0.04, 0.405, 0.92, 0.245])
            ax_a.imshow(Image.open(ann_p).convert("RGB"))
            ax_a.set_title("Detected Damage & Measurements", fontsize=9, fontweight="bold", color="#0b3d7a", pad=5)
            ax_a.axis("off")

        # Damage distribution bar chart
        bar_ax = fig.add_axes([0.08, 0.175, 0.86, 0.185])
        labels = [l for _, l, _ in DAMAGE_ORDER]
        vals = [counts[k] for k, _, _ in DAMAGE_ORDER]
        cols = [c for _, _, c in DAMAGE_ORDER]
        bars = bar_ax.bar(labels, vals, color=cols, edgecolor="#1e293b", linewidth=0.6, width=0.52)
        bar_ax.set_title("Damage Classification Summary (Counts)", fontsize=9.5, fontweight="bold",
                         color="#0f172a", pad=8)
        bar_ax.set_ylabel("Detections", fontsize=8.5, color="#334155")
        bar_ax.tick_params(axis="x", labelsize=8)
        bar_ax.tick_params(axis="y", labelsize=8)
        bar_ax.grid(axis="y", linestyle="--", alpha=0.35)
        bar_ax.set_axisbelow(True)
        ymax = max(vals) if vals else 1
        bar_ax.set_ylim(0, max(3, ymax * 1.25))
        for b, v in zip(bars, vals):
            bar_ax.text(b.get_x() + b.get_width() / 2, v + 0.08 * max(1, ymax),
                        str(v), ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#0f172a")

        # Footer / authority recommendation block
        foot_ax = fig.add_axes([0.04, 0.04, 0.92, 0.095])
        foot_ax.set_axis_off()
        foot_ax.add_patch(Rectangle((0, 0), 1, 1, facecolor="#fffbeb",
                                    edgecolor="#f59e0b", linewidth=1.0))
        rec_msg = {
            "Critical": "Immediate dispatch recommended: severe potholes or widespread alligator cracking detected.",
            "High": "Priority maintenance scheduling recommended within 7 days to prevent structural failure.",
            "Moderate": "Routine repair scheduling recommended: monitor crack propagation and patch localized defects.",
            "Low": "Road surface condition acceptable. Continue periodic drone inspection monitoring.",
        }.get(sev, "Continue periodic monitoring.")
        foot_ax.text(0.025, 0.72, "MAINTENANCE AUTHORITY RECOMMENDATION",
                     fontsize=8.2, fontweight="bold", color="#92400e", va="center")
        foot_ax.text(0.025, 0.42, rec_msg, fontsize=8.0, color="#1e293b", va="center")
        foot_ax.text(
            0.025, 0.16,
            f"Pipeline: Preprocess (CLAHE) -> LRASPP-MobileNetV3 -> YOLOv8n-seg + Distress Localizer | "
            f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            fontsize=6.9, color="#64748b", va="center"
        )

        pdf.savefig(fig)
        plt.close(fig)

        # ── PAGE 2+: Detailed Measurements Table ──
        rows_per_page = 28
        shown = detections[:280]
        total_pages = max(1, (len(shown) + rows_per_page - 1) // rows_per_page)
        for p_idx in range(total_pages):
            chunk = shown[p_idx * rows_per_page : (p_idx + 1) * rows_per_page]
            fig2 = plt.figure(figsize=(8.27, 11.69), facecolor="white")
            ax2 = fig2.add_axes([0.04, 0.06, 0.92, 0.88])
            ax2.set_axis_off()
            title = f"Detailed Road Damage Measurements (Page {p_idx + 1}/{total_pages})"
            ax2.text(0.0, 0.985, title, fontsize=11.5, fontweight="bold", color="#0b3d7a", va="top")
            ax2.text(0.0, 0.955, f"Inspection: {inspection['filename']}  |  {unit_note}  |  Total Logged: {len(detections)}",
                     fontsize=8.0, color="#475569", va="top")

            if chunk:
                table_data = []
                for i, d in enumerate(chunk, start=p_idx * rows_per_page + 1):
                    table_data.append([
                        str(i),
                        str(d["frame_idx"]),
                        d["damage_type"].title(),
                        f"({d['bbox_x']},{d['bbox_y']})",
                        d["size_display"],
                        d["length_display"],
                        d["area_display"],
                    ])
                col_labels = ["#", "Frame", "Damage Class", "Top-Left", "BBox Size", "Length", "Area"]
                tbl = ax2.table(
                    cellText=table_data,
                    colLabels=col_labels,
                    colWidths=[0.06, 0.08, 0.27, 0.14, 0.15, 0.14, 0.16],
                    loc="upper center",
                    bbox=[0.0, 0.02, 1.0, 0.90],
                )
                tbl.auto_set_font_size(False)
                tbl.set_fontsize(7.6)
                for (r, c), cell in tbl.get_celld().items():
                    cell.set_edgecolor("#cbd5e1")
                    if r == 0:
                        cell.set_facecolor("#0b3d7a")
                        cell.set_text_props(color="white", fontweight="bold")
                    elif r % 2 == 0:
                        cell.set_facecolor("#f8fafc")
            else:
                ax2.text(0.5, 0.55, "No potholes or cracks exceeded detection thresholds for this inspection.",
                         fontsize=10, color="#64748b", ha="center", va="center")

            if len(detections) > len(shown) and p_idx == total_pages - 1:
                ax2.text(0.0, 0.0, f"Note: Showing first {len(shown)} of {len(detections)} records. Export CSV for full dataset.",
                         fontsize=7.3, color="#64748b")

            pdf.savefig(fig2)
            plt.close(fig2)

    return out_path
