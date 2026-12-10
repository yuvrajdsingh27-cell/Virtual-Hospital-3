"""CareSphere — premium telemedicine portal built with Streamlit.

Run locally:   streamlit run app.py
Deploy:        Streamlit Community Cloud (settings in Secrets), or Render:
               start command  streamlit run app.py --server.port $PORT --server.address 0.0.0.0
               settings in a Secret File named secrets.toml (same text as Streamlit Secrets)
"""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st


def _load_secret_file() -> str | None:
    """Hosts such as Render keep settings in a secret file at /etc/secrets/secrets.toml.
    Its values are used exactly like Streamlit Secrets. Returns an error message if the file can't be read."""
    import os

    path = Path("/etc/secrets/secrets.toml")
    if not path.is_file():
        return None
    try:
        import tomllib

        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # usually a missing quote
        return f"The secrets.toml file has a mistake ({type(exc).__name__}). Check that every value is in quotes."
    for key, value in data.items():
        if isinstance(value, bool):
            value = "true" if value else "false"
        if isinstance(value, (str, int, float)) and not os.environ.get(key):
            os.environ[key] = str(value)
    return None


_SECRET_FILE_ERROR = _load_secret_file()

import core_config as config  # noqa: E402  (must come after the secret file is loaded)

if not config.DEMO_MODE:
    # visitors see a plain "something went wrong" instead of code details (full errors stay in the app logs)
    try:
        st.set_option("client.showErrorDetails", "none")
    except Exception:
        pass

st.set_page_config(
    page_title=f"{config.APP_NAME} · Telemedicine",
    page_icon=config.APP_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)
if _SECRET_FILE_ERROR:
    st.error(_SECRET_FILE_ERROR, icon=":material/key_off:")

import core_auth as auth  # noqa: E402
import core_comms as comms  # noqa: E402
import core_db as db  # noqa: E402
import core_nav as nav  # noqa: E402
import core_ui as ui  # noqa: E402
import page_auth as auth_page  # noqa: E402
import page_admin_dashboard as admin_dashboard  # noqa: E402
import page_admin_management as management  # noqa: E402
import page_common_messages as messages  # noqa: E402
import page_common_notifications as notifications  # noqa: E402
import page_common_profile as profile  # noqa: E402
import page_common_video as video  # noqa: E402
import page_doctor_appointments as doctor_appointments  # noqa: E402
import page_doctor_consult as consult  # noqa: E402
import page_doctor_patients as patients  # noqa: E402
import page_doctor_schedule as schedule  # noqa: E402
import page_doctor_dashboard as doctor_dashboard  # noqa: E402
import page_patient_appointments as patient_appointments  # noqa: E402
import page_patient_billing as billing  # noqa: E402
import page_patient_find_doctor as find_doctor  # noqa: E402
import page_patient_prescriptions as prescriptions  # noqa: E402
import page_patient_records as records  # noqa: E402
import page_patient_symptom_checker as symptom_checker  # noqa: E402
import page_patient_vitals as vitals  # noqa: E402
import page_patient_dashboard as patient_dashboard  # noqa: E402

ASSETS = Path(__file__).parent  # logo files sit next to app.py


def _brand_logo() -> tuple[str, str]:
    """Return (logo, icon) for st.logo: the client's own file if present, else one generated from APP_NAME."""
    for name in config.LOGO_FILES:
        path = ASSETS / name
        if path.exists():
            return str(path), str(path)
    icon_path = ASSETS / "icon.svg"
    mark = ('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#14B8A6"/>'
            '<stop offset="1" stop-color="#6366F1"/></linearGradient></defs>'
            '<rect x="2" y="4" width="40" height="40" rx="12" fill="url(#g)"/>'
            '<path d="M22 35s-11-6.6-11-14.2A6 6 0 0 1 22 17.4a6 6 0 0 1 11 3.4C33 28.4 22 35 22 35z" fill="none" '
            'stroke="#fff" stroke-width="2.6" stroke-linejoin="round"/>'
            '<path d="M13.5 24h5l2-3.5 3 7 2-3.5h5" fill="none" stroke="#fff" stroke-width="2.2" '
            'stroke-linecap="round" stroke-linejoin="round"/>')
    title = config.APP_NAME[:32]
    size = 21 if len(title) <= 14 else 18 if len(title) <= 22 else 15
    width = 60 + int(len(title) * size * 0.62)
    logo = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="48" viewBox="0 0 {width} 48">{mark}'
            f'<text x="52" y="31" font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif" font-size="{size}" '
            f'font-weight="800" fill="#F8FAFC">{escape(title)}</text></svg>')
    icon = str(icon_path) if icon_path.exists() else (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 44 48">{mark}</svg>')
    return logo, icon


@st.cache_resource(show_spinner="Preparing your secure workspace…")
def bootstrap() -> bool:
    db.init_db()
    return True


def _page(fn, title: str, icon: str, path: str, default: bool = False) -> st.Page:
    return st.Page(fn, title=title, icon=icon, url_path=path, default=default)


def build_pages(user: dict) -> tuple[dict, dict]:
    unread_m = comms.unread_messages(user["id"])
    unread_n = comms.unread_notifications(user["id"])
    msg_title = f"Messages ({unread_m})" if unread_m else "Messages"
    note_title = f"Notifications ({unread_n})" if unread_n else "Notifications"

    reg: dict[str, st.Page] = {
        "messages": _page(messages.render, msg_title, ":material/forum:", "messages"),
        "notifications": _page(notifications.render, note_title, ":material/notifications:", "notifications"),
        "profile": _page(profile.render, "Profile & settings", ":material/manage_accounts:", "profile"),
    }
    role = user["role"]
    if role == "patient":
        reg.update({
            "home": _page(patient_dashboard.render, "Dashboard", ":material/space_dashboard:", "dashboard", True),
            "find_doctor": _page(find_doctor.render, "Find a doctor", ":material/person_search:", "find-doctor"),
            "appointments": _page(patient_appointments.render, "Appointments", ":material/calendar_month:", "appointments"),
            "video": _page(video.render, "Video consult", ":material/video_call:", "video"),
            "symptoms": _page(symptom_checker.render, "Symptom checker", ":material/psychology_alt:", "symptoms"),
            "vitals": _page(vitals.render, "Vitals", ":material/monitor_heart:", "vitals"),
            "records": _page(records.render, "Health records", ":material/folder_shared:", "records"),
            "prescriptions": _page(prescriptions.render, "Prescriptions", ":material/prescriptions:", "prescriptions"),
            "billing": _page(billing.render, "Billing", ":material/receipt_long:", "billing"),
        })
        sections = {
            "": [reg["home"]],
            "Care": [reg["find_doctor"], reg["appointments"], reg["video"], reg["symptoms"]],
            "My health": [reg["vitals"], reg["records"], reg["prescriptions"]],
            "Account": [reg["messages"], reg["notifications"], reg["billing"], reg["profile"]],
        }
    elif role == "doctor":
        reg.update({
            "home": _page(doctor_dashboard.render, "Dashboard", ":material/space_dashboard:", "dashboard", True),
            "appointments": _page(doctor_appointments.render, "Appointments", ":material/calendar_month:", "appointments"),
            "consult": _page(consult.render, "Consultation room", ":material/clinical_notes:", "consult"),
            "video": _page(video.render, "Video calls", ":material/video_call:", "video"),
            "patients": _page(patients.render, "My patients", ":material/groups:", "patients"),
            "schedule": _page(schedule.render, "Schedule", ":material/edit_calendar:", "schedule"),
        })
        sections = {
            "": [reg["home"]],
            "Practice": [reg["appointments"], reg["consult"], reg["video"], reg["patients"], reg["schedule"]],
            "Account": [reg["messages"], reg["notifications"], reg["profile"]],
        }
    else:
        reg.update({
            "home": _page(admin_dashboard.render, "Analytics", ":material/monitoring:", "dashboard", True),
            "users": _page(management.users_page, "Users", ":material/manage_accounts:", "users"),
            "verify": _page(management.verification_page, "Doctor verification", ":material/verified_user:", "verification"),
            "all_appts": _page(management.appointments_page, "Appointments", ":material/event_note:", "all-appointments"),
            "audit": _page(management.audit_page, "Audit log", ":material/policy:", "audit"),
            "data_safety": _page(management.data_safety_page, "Data safety", ":material/shield_lock:", "data-safety"),
        })
        sections = {
            "": [reg["home"]],
            "Manage": [reg["users"], reg["verify"], reg["all_appts"], reg["audit"], reg["data_safety"]],
            "Account": [reg["notifications"], reg["profile"]],
        }
    return sections, reg


def sidebar(user: dict) -> None:
    with st.sidebar:
        role_icon = {"patient": "person", "doctor": "stethoscope", "admin": "admin_panel_settings"}[user["role"]]
        ui.html_block(
            f'<div class="cs-user">{ui.avatar(user["full_name"], user["avatar_color"], 40)}'
            f'<div><div class="n">{ui.esc(user["full_name"])}</div>'
            f'<div class="r">{ui.icon(role_icon, 13)} {ui.esc(user["role"])}</div></div></div>'
        )
        if st.button("Sign out", icon=":material/logout:", width="stretch", key="logout"):
            auth.logout()
            st.rerun()
        st.caption(f"Emergency? Call **{config.EMERGENCY_NUMBER}**")
        if config.SUPPORT_CONTACT:
            st.caption(f"Support: {config.SUPPORT_CONTACT}")
        if config.DEMO_MODE and user["role"] == "admin":
            st.caption("🧪 Demo mode is on. Set DEMO_MODE = false in Secrets before real patients sign up.")


def main() -> None:
    bootstrap()
    ui.inject_css()

    user = auth.current_user()
    if user is not None and auth.check_idle():
        user = None
    if user is None:
        pg = st.navigation([st.Page(auth_page.render, title="Sign in", icon=":material/login:", url_path="login",
                                    default=True)], position="hidden")
        pg.run()
        return

    logo, icon = _brand_logo()
    st.logo(logo, size="large", icon_image=icon)
    sections, registry = build_pages(user)
    nav.register(registry)
    pg = st.navigation(sections)
    sidebar(user)
    pg.run()


main()
