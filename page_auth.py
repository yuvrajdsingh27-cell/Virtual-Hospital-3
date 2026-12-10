"""Sign-in / registration landing page."""
from __future__ import annotations

from datetime import date

import streamlit as st

import core_auth as auth
import core_config as config
import core_db as db
import core_ui as ui
from core_security import password_strength
from core_seed import DEMO_ACCOUNTS, active_admins, ensure_admin

FEATURES = [
    ("videocam", "HD video consultations", "Meet verified doctors from home in under 15 minutes."),
    ("prescriptions", "Instant e-prescriptions", "Download a clean PDF prescription right after your call."),
    ("monitor_heart", "Vitals & records in one place", "Track BP, sugar and SpO₂ trends and share reports securely."),
    ("health_and_safety", "Smart symptom triage", "Know how urgent it is and which specialist to see."),
]


def _hero() -> None:
    feats = "".join(
        f'<div class="cs-feat"><div class="ic">{ui.icon(ic, 21)}</div><div><b>{ui.esc(t)}</b><div>{ui.esc(d)}</div></div></div>'
        for ic, t, d in FEATURES
    )
    ui.html_block(
        f"""
<div class="cs-auth-hero">
  <div style="display:flex;align-items:center;gap:10px;">
    <div style="width:42px;height:42px;border-radius:13px;background:linear-gradient(135deg,#14B8A6,#6366F1);
                display:flex;align-items:center;justify-content:center;">{ui.icon("cardiology", 24, "#fff")}</div>
    <div style="font-weight:800;font-size:1.25rem;">{ui.esc(config.APP_NAME)}</div>
  </div>
  <h1>Healthcare that comes<br/>to you.</h1>
  <p class="lead">{ui.esc(config.APP_TAGLINE)}</p>
  {feats}
  <div class="cs-trust">
    <div><div class="v">12+</div><div class="l">Specialties</div></div>
    <div><div class="v">24×7</div><div class="l">Access to records</div></div>
    <div><div class="v">256-bit</div><div class="l">PBKDF2 hashed logins</div></div>
  </div>
</div>"""
    )


def _sign_in() -> None:
    with st.form("login_form", border=False):
        email = st.text_input("Email", placeholder="you@example.com")
        password = st.text_input("Password", type="password", placeholder="••••••••")
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch", icon=":material/login:")
    if submitted:
        ok, msg = auth.login(email, password)
        if ok:
            st.toast(msg, icon="👋")
            st.rerun()
        st.error(msg)

    if not config.DEMO_MODE:
        if db.setup_complete():
            st.caption("New here? Open **Create account**. Doctors can register too; an administrator verifies "
                       "each doctor's licence before their profile goes live.")
        return
    st.markdown("<div class='cs-note' style='margin:14px 0 6px 0;'>Explore instantly with a demo account</div>",
                unsafe_allow_html=True)
    cols = st.columns(3)
    icons = {"Patient": ":material/person:", "Doctor": ":material/stethoscope:", "Admin": ":material/admin_panel_settings:"}
    for col, (label, email, pw) in zip(cols, DEMO_ACCOUNTS):
        if col.button(label, key=f"demo_{label}", width="stretch", icon=icons[label]):
            ok, msg = auth.login(email, pw)
            if ok:
                st.rerun()
            st.error(msg)
    with st.expander("Demo credentials"):
        for label, email, pw in DEMO_ACCOUNTS:
            st.markdown(f"**{label}** · `{email}` · `{pw}`")


def _register() -> None:
    role_label = st.segmented_control("I am a", ["Patient", "Doctor"], default="Patient", key="reg_role",
                                      width="stretch")
    role = "doctor" if role_label == "Doctor" else "patient"
    with st.form("register_form", border=False):
        c1, c2 = st.columns(2)
        full_name = c1.text_input("Full name", key="reg_name",
                                  placeholder="Dr. Jane Doe" if role == "doctor" else "Jane Doe")
        email = c2.text_input("Email address", key="reg_email", placeholder="you@example.com")
        c3, c4 = st.columns(2)
        phone = c3.text_input("Mobile", key="reg_phone", placeholder="+91 98xxxxxxx")
        city = c4.text_input("City", key="reg_city")
        c5, c6 = st.columns(2)
        gender = c5.selectbox("Gender", config.GENDERS, index=None, key="reg_gender")
        dob = c6.date_input("Date of birth", value=None, min_value=date(1920, 1, 1), max_value=date.today(),
                            key="reg_dob")

        doctor = None
        if role == "doctor":
            st.markdown("**Professional details**")
            d1, d2 = st.columns(2)
            specialty = d1.selectbox("Specialty", config.SPECIALTIES, key="reg_spec")
            license_no = d2.text_input("Medical registration no.", key="reg_lic", placeholder="e.g. MCI-12345")
            d3, d4, d5 = st.columns(3)
            qualification = d3.text_input("Qualification", key="reg_qual", placeholder="MBBS, MD")
            experience = d4.number_input("Experience (yrs)", 0, 60, 3, key="reg_exp")
            fee = d5.number_input(f"Fee ({config.CURRENCY})", 100, 10000, 500, step=50, key="reg_fee")
            d6, d7 = st.columns(2)
            languages = d6.text_input("Languages", "English, Hindi", key="reg_lang")
            hospital = d7.text_input("Clinic / hospital", key="reg_hosp")
            doctor = dict(specialty=specialty, license_no=license_no.strip(), qualification=qualification,
                          experience_years=experience, fee=fee, languages=languages, hospital=hospital)

        p1, p2 = st.columns(2)
        password = p1.text_input("Create password", type="password", key="reg_pw")
        confirm = p2.text_input("Confirm password", type="password", key="reg_pw2")
        st.caption("Use 8+ characters with upper & lower case letters, a number and a symbol.")
        agree = st.checkbox(
            "I agree to the Terms of Service and consent to teleconsultation as per the Telemedicine Practice Guidelines.",
            key="reg_agree",
        )
        submitted = st.form_submit_button("Create account", type="primary", width="stretch", icon=":material/person_add:")

    if submitted:
        if password != confirm:
            st.error("Passwords don't match.")
        elif not agree:
            st.error("Please accept the terms to continue.")
        else:
            ok, msg = auth.register(role, full_name, email, password, phone=phone, gender=gender,
                                    dob=dob.isoformat() if dob else None, city=city, doctor=doctor)
            if ok:
                score, label = password_strength(password)
                st.success(msg + f" Password strength: {label}."
                           + (" Doctor profiles go live after admin verification." if role == "doctor" else ""))
                st.balloons()
            else:
                st.error(msg)


def render() -> None:
    left, right = st.columns([1.1, 1], gap="large", vertical_alignment="top")
    with left:
        _hero()
    with right:
        st.markdown(f"## Welcome to {config.APP_NAME}")
        st.caption("Sign in to book consultations, manage your health records and more.")
        if st.session_state.pop("_timed_out", False):
            st.info(f"You were signed out after {config.IDLE_TIMEOUT_MINUTES} minutes without activity. "
                    "Please sign in again.", icon=":material/lock_clock:")
        if config.DEMO_MODE:
            st.caption("🧪 This is a demo version. Please don't enter real personal or health details.")
        is_open = db.setup_complete()
        if not is_open:
            st.info("**Opening soon.** We're finishing the set-up of this portal. Registration will open shortly.",
                    icon=":material/construction:")
        with ui.card("auth"):
            if is_open:
                t1, t2 = st.tabs(["Sign in", "Create account"])
                with t1:
                    _sign_in()
                with t2:
                    _register()
            else:
                _sign_in()
                st.caption("Administrator: sign in and open **Data safety** to finish the set-up.")
        if not config.DEMO_MODE and active_admins() == 0:
            status = ensure_admin()
            if status != "created":
                hint = {
                    "missing": "Add ADMIN_EMAIL and ADMIN_PASSWORD in the app's Secrets, then reboot the app.",
                    "weak": "ADMIN_PASSWORD in Secrets is too weak: use 8+ characters with upper and lower case, "
                            "a number and a symbol.",
                    "invalid": "ADMIN_EMAIL in Secrets is not a valid email address.",
                }.get(status, "Check ADMIN_EMAIL and ADMIN_PASSWORD in the app's Secrets.")
                st.warning(f"**No administrator account yet.** {hint}", icon=":material/admin_panel_settings:")
        if config.SUPPORT_CONTACT:
            st.caption(f"Need help? {config.SUPPORT_CONTACT}")
        ui.medical_disclaimer()
