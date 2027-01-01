# Drone-Based Automated Road Damage Detection and Classification

An end-to-end **AI-powered road damage detection, citizen complaint, government inspection, and road maintenance management** platform built with **PyTorch (LRASPP-MobileNetV3-Large)**, **Ultralytics YOLOv8 (`yolov8n-seg.pt`)**, **OpenCV**, **SQLite (`WAL`)**, **React 18**, and **Tailwind CSS 3**.

It provides independent, role-based dashboards for **Citizens**, **Maintenance Officials**, and **Administrators** across mobile, tablet, and desktop screens, plus a **standalone CLI video processor**.

---

## Key Features

### 1. AI Inspection Pipeline (10 Steps)
1. **Media Input:** Drone/ground images & videos (plus workspace samples and mobile camera capture)
2. **Web Upload & Complaint Intake:** Road name, **district / mandal / village**, GPS coordinates (`Use My GPS` button), damage category, notes, optional `px/m` calibration, frame step
3. **Preprocessing:** Resize (max 1280px), normalization, CLAHE contrast enhancement
4. **Semantic Segmentation:** **LRASPP-MobileNetV3-Large** (`384px`)
5. **Detection & Localization:** **YOLOv8n-seg** (`448px`) + OpenCV road-distress detectors
6. **Classification & Sizing:** **Pothole**, **Longitudinal Crack**, **Transverse Crack**, and **Alligator Crack** in exact pixels (`px` / `px²`) or calibrated metric units (`cm` / `m` / `m²`)
7. **Report Generation:** Automated **PDF** and **CSV** reports (`report_gen.py`)
8. **SQLite Storage:** Persistent `data/road_damage.db` (`WAL` mode) with hot backup support
9. **Results Dashboard:** Before/after comparison slider, keyframe timeline player, filterable measurement table, report downloads
10. **Verification, Maintenance & Dispatch:** Official AI review → Work orders → Repair evidence & before/after review → Citizen notifications & SMTP email dispatch

### 2. Role-Based Access Control (Enforced Server-Side)
- **Citizen (`user`):**
  - Overview KPIs (total, pending, under review, in progress, resolved)
  - Report Road Damage (image/video upload, mobile camera capture, browser GPS, district/mandal/village)
  - View own AI detection results & download own PDF/CSV reports
  - **My Complaints:** 9-stage status timeline (`Submitted → AI Processing → Official Review → Approved → Maintenance Assigned → In Progress → Repair Completed → Official Verified → Resolved`), approved before/after repair evidence, 1–5 star feedback & rating, and **Reopen Complaint**
  - Profile management, Change Password, Notifications, Forgot/Reset Password
- **Official (`official`):**
  - Jurisdiction-scoped dashboard enforced via **district / mandal / village** and area keywords
  - **Inspection Verification:** Approve or reject AI detections with remarks (work orders are **not** auto-created)
  - **Maintenance Teams & Work Orders:** Create teams, assign work orders with priority/deadline/instructions, workflow (`Pending → Assigned → In Progress → Completed → Verified`, plus `Rejected / Rework Required` with mandatory reason)
  - **Repair Evidence:** Upload completion photos/videos, compare before & after, approve/reject evidence
  - **Road Damage Map & Analytics:** Interactive GPS coordinate plot (with OpenStreetMap links), filters by severity/type/area, real DB-backed statistics & AI inference timings
  - **Authority Dispatch:** Compose HTML emails with attachments, `.EML` draft export, dispatch logs, read-only Area Officials Directory
  - Profile management (jurisdiction read-only), Change Password, Notifications, Forgot/Reset Password
- **Admin (`admin`):**
  - Full global access across all jurisdictions
  - **User & Official Management:** Search/filter, create/edit accounts, assign departments & jurisdictions, activate/deactivate, delete, and **initiate secure email password reset** (no plaintext passwords or backdoors)
  - **System Administration:** AI processing monitoring, active session listing & revocation, SQLite health check (`integrity_check`, `WAL`, size, table counts) & **hot database backups**, full audit logs (with IP), Area Officials Directory management, and SMTP configuration

### 3. Security & Password Recovery
- **Password Policy:** New registrations, resets, and password changes enforce **12+ characters** with uppercase, lowercase, number, and special character, reject common weak passwords, and prevent reuse of the current password.
- **Show/Hide Toggle:** Reusable eye button (`PasswordInput.jsx`) on all password inputs (duplicate Edge reveal icon hidden).
- **Forgot Password / Reset Password:**
  - `Forgot Password?` link on the Sign In screen opens the recovery view.
  - CSPRNG tokens (`secrets.token_urlsafe(32)`), stored strictly as **SHA-256 hashes** in `password_reset_tokens`.
  - **30-minute expiry**, **single-use**, invalidates older tokens on reissue, generic `200` response (email enumeration protection), rate-limited (`5` / 15 min per `(ip, email)`, `15` / 15 min per IP → `429`).
  - Uses `email_service.py` SMTP integration and `APP_BASE_URL` (never logs tokens or reset URLs; returns explicit error if SMTP fails/is unconfigured).
  - Successful reset **revokes all existing sessions**.
- **Change Password:** Requires current password; **revokes all other active sessions** while keeping the current one alive.
- **Sessions & CSRF:** New session tokens are stored hashed (SHA-256) in SQLite; cookie-authenticated mutating requests enforce same-origin checks; all protected APIs enforce backend RBAC & ownership/jurisdiction checks.

---

## Tech Stack

- **Backend:** Python 3.13, `ThreadingHTTPServer`, SQLite (`WAL`), OpenCV, NumPy, Matplotlib, Pillow
- **AI / Computer Vision:** PyTorch, TorchVision (`LRASPP-MobileNetV3-Large`), Ultralytics (`YOLOv8n-seg`)
- **Frontend:** React 18, Vite 6, Tailwind CSS 3, `lucide-react`
- **Email:** SMTP (`STARTTLS` / `SSL` — Gmail App Password, Outlook/M365, Zoho, Yahoo, or custom)

---

## Project Structure

```text
├── app.py                        # HTTP server, REST API, RBAC guards, AI pipeline worker
├── api_extensions.py             # Recovery, profile, complaints, work orders, evidence, map, analytics, admin ops
├── auth.py                       # PBKDF2 hashing, SHA-256 token hashing, password policy, jurisdiction RBAC
├── database.py                   # SQLite schema, safe migrations, CRUD, analytics, hot backup (BASE_DIR anchored)
├── email_service.py              # SMTP dispatch, password reset emails, HTML templates, .EML drafts
├── report_gen.py                 # PDF & CSV report generator
├── Semantic segmentation ai.py   # CV/AI detection, segmentation, sizing & standalone CLI processor
├── yolov8n-seg.pt                # YOLOv8n segmentation weights (used by backend)
├── yolov8s-seg.pt                # YOLOv8s segmentation weights
├── .env.example                  # Sample SMTP, APP_BASE_URL & official routing config
├── frontend/                     # Responsive React.js + Tailwind CSS app (Vite)
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/           # AuthGate, Topbar, PipelineBar, OverviewTab, UploadTab, ResultsTab,
│   │                             # CitizenComplaintsTab, DatabaseTab, OfficialWorkflowTab, MapAnalyticsTab,
│   │                             # AuthorityTab, AdminTab, ProfileTab, PasswordInput, PasswordStrength, etc.
│   └── dist/                     # Production build served automatically by app.py
├── templates/ & static/          # Legacy HTML/CSS/JS fallback (used if frontend/dist is missing)
└── data/                         # Runtime DB, uploads, results, reports, evidence, backups (gitignored)
```

### Database Tables (`data/road_damage.db`)
`users`, `sessions`, `password_reset_tokens`, `inspections`, `detections`, `complaints`, `maintenance_teams`, `work_orders`, `repair_evidence`, `authority_logs`, `officials`, `app_settings`, `email_logs`, `notifications`, `audit_logs`, `activity_logs`.

---

## Setup & Installation

### 1. Python Backend

```powershell
.\venv\Scripts\python.exe -m pip install ultralytics opencv-python torch torchvision numpy tqdm pillow matplotlib
```

*(Note: If the folder was moved on Windows, use `.\venv\Scripts\python.exe -m pip` instead of `venv\Scripts\pip.exe`, or recreate `venv`.)*

### 2. Environment Variables (`.env`)

Copy `.env.example` to `.env` and fill in your SMTP credentials and base URL:

```powershell
Copy-Item .env.example .env
```

Optional key for password reset email links when hosting outside localhost:
```env
APP_BASE_URL=http://127.0.0.1:8000
```

For Gmail, enable 2-Step Verification and generate a 16-character **App Password** for `SMTP_PASS`. SMTP settings can also be managed inside the **Admin** UI under **Authority Dispatch**.

### 3. React + Tailwind Frontend

```powershell
cd frontend
npm install
npm run build
cd ..
```

`app.py` automatically serves `frontend/dist/` at `/`.

---

## Running the Application

### Web Application (Production Build)

```powershell
.\venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:8000` in your browser (`Ctrl+F5` after rebuilding).

Default demo accounts (seeded only when the `users` table is empty — update passwords via **Profile → Change Password**):

| Role | Email | Password |
| --- | --- | --- |
| Citizen User | `user@roaddamage.local` | `User@123` |
| Official (PWD) | `official@roaddamage.local` | `Official@123` |
| Admin | `admin@roaddamage.local` | `Admin@123` |

*(Existing demo passwords continue to work for login; all new registrations, password resets, and password changes require 12+ character complex passwords.)*

### Frontend Development Mode (Hot Reload)

Run `.\venv\Scripts\python.exe app.py` in one terminal, and in another:

```powershell
cd frontend
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Run `npm run build` inside `frontend/` to update the production bundle.

### Standalone CLI Video Processor

```powershell
.\venv\Scripts\python.exe "Semantic segmentation ai.py" "road.mp4 (3).mp4" 4 -o output_segmented.mp4
```

Optional flags:
- `--px-per-m <value>`: Calibration scale (pixels per meter) to display `cm` / `m` instead of `px`
- `--headless`: Run without opening an OpenCV preview window
- Pass `0` as the source to use a webcam

---

## Notes

- Secrets (`.env`), runtime data (`data/`), backups (`data/*.bak`, `data/backups/`), `screenshots/`, `venv/`, `frontend/node_modules/`, and `output_*.mp4` are excluded via `.gitignore`.
- The **Road Damage Map** uses a self-contained SVG GPS coordinate plot with direct **OpenStreetMap** links per marker so it works offline without broken tile requests.
- `README.d.md` is a legacy copy kept from the earlier repository state.
