# 🩺 CareSphere: Telemedicine Portal

A full-featured telemedicine platform built entirely in Python with Streamlit. It has separate workspaces for **patients**, **doctors** and **admins**, covering booking, payments, video consultations, e-prescriptions, vitals tracking, health records, secure messaging and platform analytics.

---

## ✨ Features

### For patients
| | |
|---|---|
| **Find a doctor** | Search and filter by specialty, fee, rating and language. View doctor profiles and reviews and see the next available slot |
| **Book & pay** | Pick a date and time slot, then choose video, audio or chat. A demo checkout (UPI / card / net banking / wallet) shows the price with platform fee and GST |
| **Manage appointments** | Join, reschedule, cancel (full refund up to 2 h before the slot), view the consultation summary and rate the doctor |
| **Video consult** | Jitsi-powered rooms that open 15 min before the slot. You can join in the page or in a new tab, test your camera and mic, and send a quick message |
| **Symptom checker** | Rule-based triage that screens red flags (emergency → call 112), scores urgency and recommends a specialist. An optional **AI health assistant** is available (Anthropic Claude) |
| **Vitals tracker** | Log BP, heart rate, glucose, SpO₂, temperature and weight. Trend charts show normal-range bands and AHA BP categories, with alerts and CSV export |
| **Health records** | Upload PDFs, images or text reports, then preview, download or delete them. Doctors you consult can see them |
| **Prescriptions** | Download a branded PDF for each consultation and see your daily medicine schedule |
| **Billing** | GST invoices (PDF), spending insights and refund tracking |
| **Messages & notifications** | Secure doctor–patient chat with read receipts, plus a notification centre |

### For doctors
- **Dashboard**: today's agenda, earnings, consultation trends, consultation mix and latest reviews
- **Consultation room**: video, a full patient chart (allergies, conditions, vitals trend, history, shared records), **SOAP notes** and an **e-prescription builder** with quick-add templates and an allergy-conflict warning. One click completes the visit and sends notes and the PDF prescription to the patient
- **Appointments**: filter, start, cancel (auto-refund) and mark no-shows
- **My patients**: searchable panel with drill-down into visit history
- **Schedule**: weekly availability editor with a live free-slot preview

### For admins
- **Analytics**: patients, consultations, gross bookings, platform fees, daily appointment trend, channel mix, revenue by specialty, monthly revenue, top doctors and patients by city
- **Doctor verification**: approve or reject new doctors before they go live
- **User management**: search, filter, deactivate/reactivate and CSV export
- **All appointments**: monitor bookings and cancel with refund
- **Audit log**: every sign-in, booking and clinical action, with CSV export

### Under the hood
- PBKDF2-SHA256 salted password hashing (600,000 rounds, older hashes upgraded at sign-in), password strength rules
- Lockout after 5 failed attempts per account, plus a per-session limit and a short delay on every failed sign-in
- One generic sign-in error, so nobody can test which emails are registered
- Automatic sign-out after 30 minutes without activity; a page reload always signs out
- Every page checks the user's role; admin actions are checked again in the data layer
- Anything a user types is escaped before it is shown, so pasted code can't run in other people's browsers
- Uploads are accepted only if the file content really is a PDF, PNG, JPG or plain text
- Unguessable 128-bit video room names; error details hidden from visitors in live mode
- Two-step login (TOTP) for admins and doctors: a 6-digit code from Google Authenticator / Authy, with
  10 one-time backup codes; the shared secret is encrypted at rest. Break-glass reset via TWOFACTOR_RESET
- Tamper-evident audit log: every entry is SHA-256 hash-chained to the one before it, so any later edit or
  deletion is detected (Admin -> Audit log shows a live tamper-check)
- Idle sign-out (30 min) plus an absolute session limit (12 h); a page reload always signs out
- Quantum-ready crypto: AES-256 at rest and SHA-256 hashing both resist known quantum attacks
- Role-based navigation (`st.navigation`), with each role seeing only its own pages
- PostgreSQL (e.g. Neon) via `DATABASE_URL` for permanent storage, always over TLS; SQLite file for demos
- AES-256-GCM encryption of health data inside the app (`DATA_KEY`): visit reasons, clinical notes, prescriptions,
  allergies and conditions, messages, notifications, uploaded files. A stolen database copy reveals none of it
- Admin **Data safety** page: storage / connection / encryption status, key generator, backup download and restore
- Foreign keys, transactions and a unique index that prevents double-booking a slot
- Realistic demo data is generated on first launch: 13 doctors, 20+ patients, 4 months of history
- Custom design system: Inter and Plus Jakarta Sans fonts, a dark sidebar, gradient hero cards and Plotly charts
- Smoke tests for every page (`pytest -q`)

---

## 🔑 Demo accounts (demo mode only)

In demo mode the sign-in page has one-click demo buttons, or you can use these. In live mode (`DEMO_MODE = false`) all of them are disabled.

| Role | Email | Password |
|---|---|---|
| Patient | `patient@caresphere.demo` | `Patient@123` |
| Doctor | `doctor@caresphere.demo` | `Doctor@123` |
| Admin | `admin@caresphere.demo` | `Admin@123` |

All other seeded doctors and patients use the password `Demo@123`.

---

## 🚀 Run locally

```bash
git clone https://github.com/<your-username>/telemedicine-portal.git
cd telemedicine-portal
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. The database (`data/telemed.db`) is created and filled with demo data automatically on the first run. Delete that file at any time to start fresh.

---

## ☁️ Deploy with GitHub + Streamlit Community Cloud (free)

1. **Create a GitHub repository.** On github.com, click **New repository**, name it `telemedicine-portal`, and leave "Add a README" unticked.
2. **Upload the files.** In your repo, click **Add file → Upload files**, then **choose your files**. Select **all** the files (Ctrl+A / Cmd+A) and click **Commit changes**. Every file sits at the top level, so there are no folders to worry about.
   *(Optional)* For the custom fonts, also add the theme file: **Add file → Create new file**, name it `.streamlit/config.toml`, and paste in the contents of that file.
3. **Deploy.** Go to **[share.streamlit.io](https://share.streamlit.io)**, sign in with GitHub, click **Create app → Deploy a public app from GitHub**, and pick:
   - Repository: `<your-username>/telemedicine-portal`
   - Branch: `main`
   - Main file path: `app.py`
   - *Advanced settings →* Python 3.12 (recommended)
4. Click **Deploy**. In 2–3 minutes you'll get a public URL like `https://<your-app>.streamlit.app`.
5. **Settings (no code needed).** Open **App → Settings → Secrets**, paste the block below and edit it, then click **Save** and **Reboot app**:
   ```toml
   APP_NAME = "Sunrise Clinic Telehealth"      # brand name everywhere (logo, PDFs, video rooms)
   APP_TAGLINE = "Consult trusted doctors from home."
   SUPPORT_CONTACT = "support@yourclinic.com"
   DEMO_MODE = false                           # true = sample data + demo logins
   ADMIN_NAME = "Clinic Administrator"
   ADMIN_EMAIL = "admin@yourclinic.com"
   ADMIN_PASSWORD = "Choose-A-Strong-Passw0rd!"
   # ANTHROPIC_API_KEY = "sk-ant-..."          # optional AI assistant
   ```

> **Note on data:** without `DATABASE_URL`, the portal uses a SQLite file. Streamlit Community Cloud wipes that file whenever the app restarts, which is fine for a demo only. For real patients, set `DATABASE_URL` (a free Neon Postgres database in AWS US West (Oregon) sits close to Streamlit's US servers) and `DATA_KEY`. The admin **Data safety** page walks through both.

### Docker (any cloud: Render, Railway, Fly.io, AWS, GCP, Azure)
```bash
docker build -t caresphere .
docker run -p 8501:8501 -v $(pwd)/data:/app/data caresphere
```

---

## ⚙️ Configuration

### Settings in Secrets (no code changes)

| Secret | Default | What it does |
|---|---|---|
| `APP_NAME` | `CareSphere` | Brand name on every page, the sidebar logo, PDFs and video room names |
| `APP_TAGLINE` | built-in tagline | Line under the name on the sign-in page |
| `SUPPORT_CONTACT` | empty | Shown on the sign-in page and in the sidebar |
| `DEMO_MODE` | `true` | `true`: sample data and public demo logins. `false`: clean live portal, with demo logins disabled |
| `DATABASE_URL` | empty | Postgres connection string (e.g. Neon). Empty = temporary SQLite file |
| `DATA_KEY` | empty | Encryption key for health data. Generate it on Admin → Data safety; never change it |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME` | empty | Administrator account created automatically on first start (required in live mode; the password needs 8+ characters with upper and lower case, a number and a symbol) |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | empty | Optional AI health assistant |

To use the client's own logo, upload it next to `app.py` as `client_logo.png` (or `.svg` / `.jpg`).

### Settings in code

Everything else lives in **`core_config.py`**:

| Setting | Default | What it does |
|---|---|---|
| `TIMEZONE` | `Asia/Kolkata` | All scheduling happens in this time zone |
| `CURRENCY` | `₹` | Display currency |
| `PLATFORM_FEE` / `GST_RATE` | `49` / `18%` | Pricing breakdown on checkout and invoices |
| `REFUND_WINDOW_HOURS` | `2` | Full refund if cancelled earlier than this |
| `VIDEO_BASE_URL` | `https://meet.jit.si` | Any Jitsi-compatible server |
| `EMERGENCY_NUMBER` | `112` | Shown on emergency screens |
| `SPECIALTIES` | 12 specialties | Doctor categories |

Theme colours and fonts are in **`.streamlit/config.toml`**. Component styles are in **`core_ui.py`**.

---

## 🗂️ Project structure

Every file sits at the top level, so uploading to GitHub is simple.

```
app.py                         # Entry point: auth gate, role-based navigation, sidebar
requirements.txt
core_config.py                 # Branding, locale, pricing, integrations  ← edit this to customise
core_db.py                     # Schema, SQLite/Postgres connections, backup & restore
core_crypto.py                 # Field encryption of health data (AES-256-GCM)
core_security.py               # PBKDF2 hashing, validation
core_auth.py                   # Login, lockout, registration, sessions
core_users.py                  # Profiles, doctor directory, availability, admin
core_appointments.py           # Slots, booking, payments, cancel/reschedule, reviews, invoices
core_clinical.py               # Vitals, records, SOAP notes, prescriptions
core_comms.py                  # Messages, notifications, audit log
core_analytics.py              # Dashboard aggregations
core_triage.py                 # Symptom triage engine
core_ai.py                     # Optional Claude health assistant
core_pdf.py                    # Prescription & invoice PDFs
core_ui.py                     # Design system (CSS, cards, badges, charts)
core_nav.py / core_timeutil.py / core_seed.py
page_auth.py                   # Sign in / create account
page_patient_*.py              # Patient pages
page_doctor_*.py               # Doctor pages
page_admin_*.py                # Admin pages
page_common_*.py               # Video, messages, notifications, profile
icon.svg                       # Sidebar icon (the logo is generated from APP_NAME)
test_smoke.py                  # Tests: every page renders + core flows
.streamlit/config.toml         # Optional theme (fonts & colours)
.streamlit/secrets.toml.example  # Every setting, ready to paste into Secrets
```

Run the tests with `pip install pytest && pytest -q`.

---

## 🏥 Production checklist

This project is a complete, working foundation. Before treating real patients, add the following:

- **Database:** set `DATABASE_URL` and `DATA_KEY` (done in code; see the Data safety page). For longer restore history than Neon Free's, use a paid Neon plan, and download a backup weekly.
- **Payments:** replace the demo checkout in `core_appointments.py → book()` with Razorpay, Stripe or PayU, and confirm bookings from payment webhooks.
- **Video:** public `meet.jit.si` limits embedded calls (5 minutes and moderator sign-in). For production, use a self-hosted Jitsi, Jitsi-as-a-Service (8x8), Daily, Twilio or Agora, and set `VIDEO_BASE_URL`.
- **File storage:** move uploaded records to encrypted object storage (S3 or GCS) with signed URLs.
- **Auth:** add OTP/email verification and password reset. Streamlit's built-in `st.login` (OIDC) also supports Google and Microsoft sign-in.
- **Compliance (India):** Telemedicine Practice Guidelines 2020 (doctor registration display, consent, record keeping), the Digital Personal Data Protection Act 2023, and ABDM/ABHA integration if needed. Elsewhere, check HIPAA (US) or GDPR (EU).
- **Notifications:** connect email or SMS (SendGrid, Twilio, MSG91) to `notify()` in `core_comms.py`.

---

## ⚕️ Disclaimer

This software is provided for demonstration and educational purposes. The symptom checker and AI assistant give general guidance, not a diagnosis. It is not a substitute for professional medical care. In an emergency, call your local emergency number (112 in India).
