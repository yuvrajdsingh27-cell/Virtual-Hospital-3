"""Central configuration. Change branding, locale and integrations here.

The settings marked "Secrets" can be changed WITHOUT editing code:
  • Streamlit Community Cloud → your app → Settings → Secrets, or
  • a local .streamlit/secrets.toml file, or environment variables.
See .streamlit/secrets.toml.example for every option.
"""
from __future__ import annotations

import os
from pathlib import Path


def get_secret(name: str, default: str | None = None) -> str | None:
    """Read a value from st.secrets or the environment without crashing."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st

        return st.secrets.get(name, default)  # type: ignore[no-any-return]
    except Exception:
        return default


def get_flag(name: str, default: bool) -> bool:
    value = get_secret(name, None)
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() not in ("false", "0", "no", "off")


# ── Branding (Secrets: APP_NAME, APP_TAGLINE, SUPPORT_CONTACT) ──────────────
APP_NAME = str(get_secret("APP_NAME", "CareSphere") or "CareSphere").strip()
APP_TAGLINE = str(get_secret("APP_TAGLINE", "") or "Premium virtual care — consult, diagnose and heal from anywhere.")
SUPPORT_CONTACT = str(get_secret("SUPPORT_CONTACT", "") or "")   # e.g. "support@clinic.com · +91 98xxxxxxx"
APP_ICON = "🩺"
# Put your own logo next to app.py as client_logo.png / .jpg / .svg to replace the generated one.
LOGO_FILES = ("client_logo.svg", "client_logo.png", "client_logo.jpg", "client_logo.jpeg")

# ── Mode (Secrets: DEMO_MODE, ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME) ──────
# DEMO_MODE = true  → sample doctors/patients + one-click demo logins (for presenting)
# DEMO_MODE = false → clean live portal; demo logins are disabled
DEMO_MODE = get_flag("DEMO_MODE", True)


def admin_credentials() -> tuple[str, str, str]:
    return (
        str(get_secret("ADMIN_EMAIL", "") or "").strip().lower(),
        str(get_secret("ADMIN_PASSWORD", "") or ""),
        str(get_secret("ADMIN_NAME", "") or "Administrator").strip(),
    )

# ── Locale ──────────────────────────────────────────────────────────────────
TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
CURRENCY = "₹"
CURRENCY_PDF = "Rs."          # core PDF fonts cannot render the rupee glyph
EMERGENCY_NUMBER = "112"      # India national emergency number
MENTAL_HEALTH_HELPLINE = "14416"  # Tele-MANAS (Govt. of India), 24x7

# ── Billing ─────────────────────────────────────────────────────────────────
PLATFORM_FEE = 49.0           # flat fee added to every booking
GST_RATE = 0.18               # GST applied to the platform fee
REFUND_WINDOW_HOURS = 2       # full refund if cancelled this many hours ahead

# ── Storage ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("TELEMED_DB_PATH", BASE_DIR / "data" / "telemed.db"))
MAX_UPLOAD_MB = 10
# Secrets: DATABASE_URL = permanent Postgres database (e.g. Neon). Empty = local SQLite file (demo only;
# on free Streamlit Cloud that file is wiped whenever the app restarts).
DATABASE_URL = str(get_secret("DATABASE_URL", "") or "").strip()
# Secrets: DATA_KEY = encryption key for health data (generate one in the admin "Data safety" page).
DATA_KEY = str(get_secret("DATA_KEY", "") or "").strip()
# Secrets: ALLOW_LOCAL_DATABASE = true only when self-hosting with a persistent disk (e.g. Docker volume).
ALLOW_LOCAL_DATABASE = get_flag("ALLOW_LOCAL_DATABASE", False)

# ── Video ───────────────────────────────────────────────────────────────────
# Any Jitsi-compatible server works. For production use a self-hosted Jitsi
# or Jitsi-as-a-Service (8x8) domain instead of the public meet.jit.si.
VIDEO_BASE_URL = os.getenv("VIDEO_BASE_URL", "https://meet.jit.si")

# ── Security ────────────────────────────────────────────────────────────────
PBKDF2_ITERATIONS = 600_000      # OWASP-recommended work factor for PBKDF2-SHA256
MAX_FAILED_LOGINS = 5            # per account, then a temporary lock
LOCKOUT_MINUTES = 15
SESSION_MAX_FAILS = 5            # per browser session, across any emails
SESSION_FAIL_WINDOW_MIN = 10
IDLE_TIMEOUT_MINUTES = 30        # signed out after this long without any click
SESSION_MAX_HOURS = 12           # signed out this long after signing in, active or not
MAX_PASSWORD_LEN = 128

# ── Optional AI assistant (Anthropic Claude) ────────────────────────────────
DEFAULT_AI_MODEL = "claude-sonnet-5-5"

SPECIALTIES = [
    "General Physician",
    "Cardiologist",
    "Dermatologist",
    "Pediatrician",
    "Psychiatrist",
    "Gynecologist",
    "Orthopedic",
    "ENT Specialist",
    "Neurologist",
    "Endocrinologist",
    "Pulmonologist",
    "Gastroenterologist",
]

SPECIALTY_ICONS = {
    "General Physician": "🩺",
    "Cardiologist": "❤️",
    "Dermatologist": "🧴",
    "Pediatrician": "🧸",
    "Psychiatrist": "🧠",
    "Gynecologist": "🌸",
    "Orthopedic": "🦴",
    "ENT Specialist": "👂",
    "Neurologist": "⚡",
    "Endocrinologist": "🧪",
    "Pulmonologist": "🫁",
    "Gastroenterologist": "🍽️",
}

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "Unknown"]
GENDERS = ["Female", "Male", "Non-binary", "Prefer not to say"]
CONSULT_MODES = {"video": "Video call", "audio": "Audio call", "chat": "Chat"}
RECORD_CATEGORIES = ["Lab report", "Imaging", "Prescription", "Discharge summary", "Vaccination", "Insurance", "Other"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
