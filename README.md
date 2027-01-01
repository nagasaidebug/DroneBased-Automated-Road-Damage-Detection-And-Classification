<div align="center">

# 🛣️ Drone-Based Automated Road Damage Detection and Classification

**An end-to-end AI platform for road damage detection, citizen complaints, government inspection, and maintenance management.**

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-LRASPP--MobileNetV3-EE4C2C?logo=pytorch&logoColor=white)
![YOLOv8](https://img.shields.io/badge/Ultralytics-YOLOv8n--seg-111F68)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3-06B6D4?logo=tailwindcss&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)

[Overview](#-overview) •
[Features](#-features) •
[Architecture](#-architecture) •
[Installation](#-installation) •
[Usage](#-usage) •
[Security](#-security)

</div>

---

## 📖 Overview

This platform takes road imagery from drone or ground cameras, detects and measures damage using computer vision, and manages the full repair lifecycle, from citizen complaint to verified fix.

It provides independent, role-based dashboards for **Citizens**, **Maintenance Officials**, and **Administrators** across mobile, tablet, and desktop screens, plus a standalone command-line video processor.

## ✨ Features

### AI Inspection Pipeline

| # | Stage | Description |
|---|-------|-------------|
| 1 | **Media input** | Drone or ground images and videos, workspace samples, mobile camera capture |
| 2 | **Upload & complaint intake** | Road name, district / mandal / village, GPS coordinates (`Use My GPS`), damage category, notes, optional `px/m` calibration, frame step |
| 3 | **Preprocessing** | Resize (max 1280 px), normalization, CLAHE contrast enhancement |
| 4 | **Semantic segmentation** | LRASPP-MobileNetV3-Large (384 px) |
| 5 | **Detection & localization** | YOLOv8n-seg (448 px) with OpenCV road-distress detectors |
| 6 | **Classification & sizing** | Pothole, longitudinal, transverse, and alligator cracks, in pixels (`px` / `px²`) or calibrated units (`cm` / `m` / `m²`) |
| 7 | **Report generation** | Automated PDF and CSV reports |
| 8 | **Storage** | Persistent SQLite database (WAL mode) with hot backup |
| 9 | **Results dashboard** | Before/after slider, keyframe timeline player, filterable measurement table, report downloads |
| 10 | **Verification & dispatch** | Official review → work orders → repair evidence → citizen notifications and email dispatch |

### Role-Based Access

Access control is enforced **server-side**.

<details>
<summary><b>👤 Citizen</b> (<code>user</code>)</summary>

- Overview KPIs: total, pending, under review, in progress, resolved
- Report damage with image or video upload, camera capture, browser GPS, and district / mandal / village
- View own AI detection results and download PDF/CSV reports
- Track complaints on a 9-stage timeline:
  `Submitted → AI Processing → Official Review → Approved → Maintenance Assigned → In Progress → Repair Completed → Official Verified → Resolved`
- View approved before/after repair evidence, rate (1–5 stars), give feedback, or reopen a complaint
- Profile management, password change, notifications, password recovery

</details>

<details>
<summary><b>🦺 Official</b> (<code>official</code>)</summary>

- **Jurisdiction-scoped dashboard:** restricted by district / mandal / village and area keywords
- **Inspection verification:** approve or reject AI detections with remarks (work orders are not auto-created)
- **Teams and work orders:** create teams and assign work with priority, deadline, and instructions
  - Workflow: `Pending → Assigned → In Progress → Completed → Verified`
  - `Rejected / Rework Required` requires a reason
- **Repair evidence:** upload completion photos or videos, compare before and after, approve or reject
- **Map and analytics:** GPS plot with OpenStreetMap links; severity, type, and area filters; database-backed statistics and inference timings
- **Authority dispatch:** HTML emails with attachments, `.EML` draft export, dispatch logs, read-only Area Officials Directory
- Profile management (jurisdiction read-only), password change, notifications, password recovery

</details>

<details>
<summary><b>🛡️ Administrator</b> (<code>admin</code>)</summary>

- Global access across all jurisdictions
- **User management:** search, filter, create, edit, activate, deactivate, and delete accounts; assign departments and jurisdictions; start secure email password resets
- **System administration:**
  - AI processing monitoring
  - Session listing and revocation
  - Database health checks (`integrity_check`, WAL, size, table counts) and hot backups
  - Audit logs with IP addresses
  - Area Officials Directory and SMTP configuration

</details>

## 🏗️ Architecture

<p align="center">
  <img src="Drone_Road_Damage_Detection_Architecture%20(1).png" alt="System architecture: drone media, web upload, AI pipeline, reports, database, results display, and authorities" width="100%">
</p>

<details>
<summary><b>Detailed processing workflow</b></summary>

```mermaid
flowchart TD
    A[Drone / Ground Media] --> B[Web Upload & Complaint Intake]
    B --> C[Preprocessing: Resize, Normalize, CLAHE]
    C --> D[Semantic Segmentation: LRASPP-MobileNetV3]
    D --> E[Detection: YOLOv8n-seg + OpenCV]
    E --> F[Classification & Sizing]
    F --> G[PDF / CSV Reports]
    G --> H[(SQLite Database)]
    H --> I[Results Dashboard]
    I --> J[Official Verification]
    J --> K[Work Orders & Repair Evidence]
    K --> L[Citizen Notifications & Email Dispatch]
```

</details>

## 🧰 Tech Stack

| Layer | Technologies |
|-------|--------------|
| **Backend** | Python 3.13, `ThreadingHTTPServer`, SQLite (WAL), NumPy, Matplotlib, Pillow |
| **AI / Computer vision** | PyTorch, TorchVision (LRASPP-MobileNetV3-Large), Ultralytics YOLOv8n-seg, OpenCV |
| **Frontend** | React 18, Vite 6, Tailwind CSS 3, `lucide-react` |
| **Email** | SMTP over STARTTLS / SSL (Gmail, Outlook/M365, Zoho, Yahoo, or custom) |

## 📁 Project Structure

```text
├── app.py                        # HTTP server, REST API, RBAC guards, AI pipeline worker
├── api_extensions.py             # Recovery, profiles, complaints, work orders, evidence, map, analytics, admin
├── auth.py                       # PBKDF2 hashing, token hashing, password policy, jurisdiction RBAC
├── database.py                   # Schema, safe migrations, CRUD, analytics, hot backup
├── email_service.py              # SMTP dispatch, reset emails, HTML templates, .EML drafts
├── report_gen.py                 # PDF and CSV report generator
├── Semantic segmentation ai.py   # Detection, segmentation, sizing, standalone CLI
├── yolov8n-seg.pt                # YOLOv8n segmentation weights (used by backend)
├── yolov8s-seg.pt                # YOLOv8s segmentation weights
├── .env.example                  # Sample SMTP, APP_BASE_URL, and official routing config
├── frontend/                     # React + Tailwind app (Vite)
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/           # Dashboard tabs, auth, and UI components
│   └── dist/                     # Production build served by app.py
├── templates/ & static/          # Legacy HTML/CSS/JS fallback
└── data/                         # Database, uploads, results, reports, evidence, backups (gitignored)
```

### Database Schema

Stored in `data/road_damage.db`:

| Domain | Tables |
|--------|--------|
| **Accounts & security** | `users`, `sessions`, `password_reset_tokens` |
| **Inspection** | `inspections`, `detections` |
| **Maintenance** | `complaints`, `maintenance_teams`, `work_orders`, `repair_evidence` |
| **Communication** | `authority_logs`, `officials`, `email_logs`, `notifications` |
| **System** | `app_settings`, `audit_logs`, `activity_logs` |

## 🚀 Installation

### Prerequisites

- Python 3.13
- Node.js and npm
- SMTP credentials (for email features)

### 1. Backend

Run from the project root (PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install ultralytics opencv-python torch torchvision numpy tqdm pillow matplotlib
```

> **Note:** If the project folder has been moved on Windows, use `.\venv\Scripts\python.exe -m pip` instead of `venv\Scripts\pip.exe`, or recreate the virtual environment.

### 2. Environment Variables

```powershell
Copy-Item .env.example .env
```

Fill in your SMTP credentials. Set the base URL used in password reset links when hosting outside localhost:

```env
APP_BASE_URL=http://127.0.0.1:8000
```

For Gmail, enable 2-Step Verification and use a 16-character **App Password** as `SMTP_PASS`. SMTP settings can also be managed in the Admin UI under **Authority Dispatch**.

### 3. Frontend

```powershell
cd frontend
npm install
npm run build
cd ..
```

## 💻 Usage

### Web Application

```powershell
.\venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:8000**. Press `Ctrl+F5` after rebuilding the frontend.

### Demo Accounts

Seeded only when the `users` table is empty.

| Role | Email | Password |
|------|-------|----------|
| Citizen | `user@roaddamage.local` | `User@123` |
| Official (PWD) | `official@roaddamage.local` | `Official@123` |
| Admin | `admin@roaddamage.local` | `Admin@123` |

> ⚠️ **Warning:** These credentials are public and for local demonstration only. Change them via **Profile → Change Password** before exposing the application to any network. New registrations, resets, and changes require a 12+ character complex password.

### Development Mode (Hot Reload)

Keep `app.py` running, then in a second terminal:

```powershell
cd frontend
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Run `npm run build` to update the production bundle.

### Command-Line Video Processor

```powershell
.\venv\Scripts\python.exe "Semantic segmentation ai.py" "road.mp4 (3).mp4" 4 -o output_segmented.mp4
```

| Option | Description |
|--------|-------------|
| `--px-per-m <value>` | Calibration scale (pixels per meter) to show `cm` / `m` |
| `--headless` | Run without an OpenCV preview window |
| Source `0` | Use a webcam as input |

## 🔒 Security

| Area | Protection |
|------|------------|
| **Password policy** | 12+ characters with uppercase, lowercase, number, and special character; common passwords and reuse of the current password are rejected |
| **Password storage** | PBKDF2 hashing |
| **Reset tokens** | CSPRNG-generated, stored only as SHA-256 hashes, single-use, 30-minute expiry, older tokens invalidated on reissue |
| **Enumeration protection** | Generic `200` response to reset requests |
| **Rate limiting** | 5 per 15 min per (IP, email) and 15 per 15 min per IP, then `429` |
| **Logging** | Tokens and reset URLs are never logged; SMTP failures return an explicit error |
| **Sessions** | Tokens hashed in SQLite; a reset revokes all sessions, a password change revokes all others |
| **CSRF & authorization** | Same-origin checks on mutating requests; backend RBAC and ownership/jurisdiction checks |

A reusable show/hide toggle (`PasswordInput.jsx`) is available on all password fields.

## 📝 Notes

- `.env`, `data/`, backups, `screenshots/`, `venv/`, `frontend/node_modules/`, and `output_*.mp4` are excluded through `.gitignore`.
- The Road Damage Map is a self-contained SVG coordinate plot with OpenStreetMap links, so it works offline without broken tile requests.
- `README.d.md` is a legacy copy from an earlier repository state.
