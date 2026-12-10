"""Patient home: next appointment, health snapshot, medications and activity."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

import core_appointments as appts
import core_clinical as clinical
import core_comms as comms
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import greeting, nice_dt, relative


def render() -> None:
    user = nav.require_user("patient")
    prof = users.patient_profile(user["id"])
    upcoming = appts.for_patient(user["id"], "upcoming")
    latest = clinical.latest_vitals(user["id"])
    meds = clinical.active_medications(user["id"])
    unread = comms.unread_messages(user["id"])

    ui.hero(
        f"{greeting()}, {user['full_name'].split()[0]} 👋",
        "Here's your health at a glance. Book a doctor in minutes or pick up where you left off.",
        eyebrow=f"{config.APP_NAME} · Patient portal",
        chips=[f"🩸 {prof['blood_group']}" if prof.get("blood_group") not in (None, "", "Unknown") else "🩸 Add blood group",
               f"⚖️ BMI {prof['bmi']}" if prof.get("bmi") else "⚖️ Add height & weight",
               f"⚠️ Allergy: {prof['allergies']}" if prof.get("allergies") else "✅ No known allergies"],
    )

    in_range = sum(1 for k in ("systolic", "diastolic", "heart_rate", "glucose", "spo2", "temperature")
                   if clinical.vital_status(k, latest.get(k))[1] == "green")
    ui.stat_row([
        {"label": "Upcoming visits", "value": len(upcoming), "icon": "event_available", "tone": "teal",
         "sub": nice_dt(upcoming[0]["scheduled_at"]) if upcoming else "Nothing scheduled"},
        {"label": "Active medicines", "value": len(meds), "icon": "medication", "tone": "indigo", "sub": "Last 30 days"},
        {"label": "Vitals in range", "value": f"{in_range}/6", "icon": "monitor_heart", "tone": "rose",
         "sub": "Latest readings"},
        {"label": "Messages", "value": unread, "icon": "forum", "tone": "amber", "sub": "Unread"},
    ])
    st.write("")

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        with ui.card("next"):
            st.markdown("#### Next consultation")
            if upcoming:
                a = upcoming[0]
                ok, why = appts.can_join(a)
                ui.html_block(
                    ui.person_row(a["doctor_name"], a["doctor_color"], f"{a['specialty']} · {a['qualification'] or ''}",
                                  f'<div class="cs-pill-row">{ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule")}'
                                  f'{ui.badge(config.CONSULT_MODES.get(a["mode"], a["mode"]), "indigo", "videocam")}'
                                  f'{ui.badge(relative(a["scheduled_at"]), "gray")}</div>', 56)
                )
                if a.get("reason"):
                    st.caption(f"Reason: {a['reason']}")
                b1, b2, b3 = st.columns(3)
                if b1.button("Join call", type="primary", icon=":material/videocam:", disabled=not ok,
                             help=why, width="stretch"):
                    nav.go("video", active_appt=a["id"])
                if b2.button("Message", icon=":material/chat:", width="stretch"):
                    nav.go("messages", chat_with=a["doctor_id"])
                if b3.button("Manage", icon=":material/edit_calendar:", width="stretch"):
                    nav.go("appointments")
            else:
                ui.empty("No upcoming consultations", "Find a specialist and book a slot that suits you.", "event_busy")
                if st.button("Find a doctor", type="primary", icon=":material/search:"):
                    nav.go("find_doctor")

        with ui.card("bp"):
            st.markdown("#### Blood pressure trend")
            df = clinical.vitals_frame(user["id"], days=60)
            df = df.dropna(subset=["systolic", "diastolic"]) if not df.empty else df
            if df.empty:
                ui.empty("No readings yet", "Log your vitals to see trends here.", "monitor_heart")
            else:
                fig = go.Figure()
                fig.add_hrect(y0=90, y1=120, fillcolor="#10B981", opacity=0.07, line_width=0)
                fig.add_trace(go.Scatter(x=df["recorded_at"], y=df["systolic"], name="Systolic", mode="lines+markers",
                                         line=dict(width=3, shape="spline"), marker=dict(size=5)))
                fig.add_trace(go.Scatter(x=df["recorded_at"], y=df["diastolic"], name="Diastolic", mode="lines+markers",
                                         line=dict(width=3, shape="spline"), marker=dict(size=5)))
                ui.chart(ui.style_fig(fig, 280), key="dash_bp")
                label, tone = clinical.bp_category(df.iloc[-1]["systolic"], df.iloc[-1]["diastolic"])
                ui.html_block(f"Latest: <b>{int(df.iloc[-1]['systolic'])}/{int(df.iloc[-1]['diastolic'])} mmHg</b> &nbsp;"
                              + ui.badge(label, tone))

    with right:
        with ui.card("vitals_snap"):
            st.markdown("#### Health snapshot")
            rows = ""
            for key in ("heart_rate", "spo2", "glucose", "temperature", "weight"):
                meta = clinical.VITAL_META[key]
                val = latest.get(key)
                label, tone = clinical.vital_status(key, val)
                shown = f"{val:g} {meta['unit']}" if val is not None else "—"
                rows += (f'<div class="cs-kv"><span>{meta["icon"]} {ui.esc(meta["label"])}</span>'
                         f'<span>{ui.esc(shown)} &nbsp;{ui.badge(label, tone)}</span></div>')
            ui.html_block(rows)
            if st.button("Log today's vitals", icon=":material/add_chart:", width="stretch"):
                nav.go("vitals")

        with ui.card("meds"):
            st.markdown("#### Current medicines")
            if meds:
                for m in meds[:5]:
                    ui.html_block(
                        f'<div class="cs-kv"><span>💊 <b style="color:#0F172A">{ui.esc(m["medicine"])}</b><br/>'
                        f'<span class="cs-note">{ui.esc(m["dosage"])} · {ui.esc(m["frequency"])}</span></span>'
                        f'<span class="cs-note">{ui.esc(m["duration"])}</span></div>'
                    )
            else:
                ui.empty("No active prescriptions", "", "medication")

        with ui.card("quick"):
            st.markdown("#### Quick actions")
            q1, q2 = st.columns(2)
            if q1.button("Symptom check", icon=":material/psychology_alt:", width="stretch"):
                nav.go("symptoms")
            if q2.button("Upload report", icon=":material/upload_file:", width="stretch"):
                nav.go("records")
            q3, q4 = st.columns(2)
            if q3.button("Prescriptions", icon=":material/prescriptions:", width="stretch"):
                nav.go("prescriptions")
            if q4.button("Invoices", icon=":material/receipt_long:", width="stretch"):
                nav.go("billing")

    ui.medical_disclaimer()
