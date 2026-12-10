"""Profile & security settings for every role."""
from __future__ import annotations

from datetime import date

import streamlit as st

import core_auth as auth
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_security import password_strength
from core_timeutil import nice_dt, parse


def _basic(user: dict) -> None:
    with ui.card("basic"):
        st.markdown("#### Personal details")
        with st.form("basic_form", border=False):
            c1, c2 = st.columns(2)
            name = c1.text_input("Full name", user["full_name"])
            c2.text_input("Email", user["email"], disabled=True, help="Contact support to change your login email.")
            c3, c4 = st.columns(2)
            phone = c3.text_input("Mobile", user.get("phone") or "")
            city = c4.text_input("City", user.get("city") or "")
            c5, c6 = st.columns(2)
            g_idx = config.GENDERS.index(user["gender"]) if user.get("gender") in config.GENDERS else None
            gender = c5.selectbox("Gender", config.GENDERS, index=g_idx)
            dob_val = parse(user.get("dob"))
            dob = c6.date_input("Date of birth", value=dob_val.date() if dob_val else None,
                                min_value=date(1920, 1, 1), max_value=date.today())
            if st.form_submit_button("Save details", type="primary", icon=":material/save:"):
                if len(name.strip()) < 3:
                    st.error("Name is too short.")
                else:
                    users.update_basic(user["id"], name, phone, gender, dob.isoformat() if dob else None, city)
                    st.toast("Profile updated", icon="✅")
                    st.rerun()


def _medical(user: dict) -> None:
    p = users.patient_profile(user["id"])
    with ui.card("medical"):
        st.markdown("#### Medical profile")
        st.caption("Shared with doctors you consult so they can treat you safely.")
        with st.form("med_form", border=False):
            c1, c2, c3 = st.columns(3)
            bg_idx = config.BLOOD_GROUPS.index(p["blood_group"]) if p.get("blood_group") in config.BLOOD_GROUPS else len(config.BLOOD_GROUPS) - 1
            blood = c1.selectbox("Blood group", config.BLOOD_GROUPS, index=bg_idx)
            height = c2.number_input("Height (cm)", 40.0, 250.0, float(p.get("height_cm") or 165), step=0.5)
            weight = c3.number_input("Weight (kg)", 2.0, 300.0, float(p.get("weight_kg") or 65), step=0.1)
            allergies = st.text_input("Allergies", p.get("allergies") or "", placeholder="e.g. Penicillin, peanuts")
            chronic = st.text_input("Long-term conditions", p.get("chronic_conditions") or "",
                                    placeholder="e.g. Type 2 diabetes, asthma")
            meds = st.text_area("Current medicines", p.get("current_medications") or "", height=80)
            emergency = st.text_input("Emergency contact", p.get("emergency_contact") or "",
                                      placeholder="Name (relation) · phone")
            if st.form_submit_button("Save medical profile", type="primary", icon=":material/save:"):
                users.update_patient_profile(user["id"], blood_group=blood, height_cm=height, weight_kg=weight,
                                             allergies=allergies.strip(), chronic_conditions=chronic.strip(),
                                             current_medications=meds.strip(), emergency_contact=emergency.strip())
                st.toast("Medical profile saved", icon="🩺")
                st.rerun()
        bmi = round(weight / ((height / 100) ** 2), 1) if height else None
        if bmi:
            label = "Underweight" if bmi < 18.5 else "Healthy" if bmi < 23 else "Overweight" if bmi < 27.5 else "Obese"
            tone = {"Underweight": "blue", "Healthy": "green", "Overweight": "amber", "Obese": "red"}[label]
            ui.html_block(f"BMI <b>{bmi}</b> &nbsp;{ui.badge(label, tone)} "
                          "<span class='cs-note'>(Asian-Indian cut-offs)</span>")


def _doctor(user: dict) -> None:
    d = users.doctor_profile(user["id"])
    with ui.card("pro"):
        st.markdown("#### Professional profile")
        st.markdown(ui.badge("Verified" if d.get("is_verified") else "Verification pending",
                             "green" if d.get("is_verified") else "amber", "verified")
                    + f" &nbsp;{ui.badge(d.get('specialty', ''), 'indigo')} &nbsp;{ui.badge('Reg. ' + (d.get('license_no') or '—'), 'gray')}",
                    unsafe_allow_html=True)
        with st.form("doc_form", border=False):
            c1, c2, c3 = st.columns(3)
            qual = c1.text_input("Qualification", d.get("qualification") or "")
            exp = c2.number_input("Experience (years)", 0, 60, int(d.get("experience_years") or 0))
            fee = c3.number_input(f"Consultation fee ({config.CURRENCY})", 100.0, 10000.0, float(d.get("fee") or 500), step=50.0)
            c4, c5 = st.columns(2)
            langs = c4.text_input("Languages", d.get("languages") or "")
            hosp = c5.text_input("Clinic / hospital", d.get("hospital") or "")
            bio = st.text_area("About you", d.get("bio") or "", height=110, max_chars=600)
            if st.form_submit_button("Save professional profile", type="primary", icon=":material/save:"):
                users.update_doctor_profile(user["id"], qualification=qual, experience_years=int(exp), fee=float(fee),
                                            languages=langs, bio=bio, hospital=hosp)
                st.toast("Saved", icon="✅")
                st.rerun()


def _security(user: dict) -> None:
    with ui.card("sec"):
        st.markdown("#### Security")
        ui.html_block(ui.kv("Last sign-in", nice_dt(user.get("last_login"))) + ui.kv("Member since", nice_dt(user["created_at"]))
                      + ui.kv("Password hashing", "PBKDF2-SHA256 · salted"))
        st.write("")
        with st.form("pw_form", clear_on_submit=True, border=False):
            cur = st.text_input("Current password", type="password")
            new = st.text_input("New password", type="password")
            new2 = st.text_input("Confirm new password", type="password")
            if st.form_submit_button("Change password", icon=":material/key:"):
                if new != new2:
                    st.error("New passwords don't match.")
                else:
                    ok, msg = auth.change_password(user["id"], cur, new)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.caption(f"Strength: {password_strength(new)[1]}")


def render() -> None:
    user = nav.require_user()
    ui.page_header("Profile & settings", "Manage your details, medical information and security.", "manage_accounts")
    ui.html_block(ui.person_row(user["full_name"], user["avatar_color"], f"{user['email']} · {user['role'].title()}",
                                size=64))
    st.write("")
    left, right = st.columns([1.5, 1], gap="large")
    with left:
        _basic(user)
        if user["role"] == "patient":
            _medical(user)
        elif user["role"] == "doctor":
            _doctor(user)
    with right:
        _security(user)
