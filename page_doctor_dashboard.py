"""Doctor home: today's agenda, practice KPIs and trends."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

import core_analytics as analytics
import core_appointments as appts
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import greeting, nice_date, relative


def render() -> None:
    user = nav.require_user("doctor")
    prof = users.doctor_profile(user["id"])
    k = analytics.doctor_kpis(user["id"])
    today = appts.for_doctor(user["id"], "today")

    if not prof.get("is_verified"):
        st.warning("Your profile is awaiting admin verification. Patients can't book you until it's approved.", icon="⏳")

    ui.hero(f"{greeting()}, {user['full_name']}",
            f"You have {sum(1 for a in today if a['status'] == 'confirmed')} consultation(s) left today. "
            "Everything you need — notes, history, prescriptions — is one click away.",
            eyebrow=f"{prof.get('specialty', 'Doctor')} · {prof.get('hospital') or config.APP_NAME}",
            chips=[f"⭐ {k['rating']:.1f} rating ({k['reviews']} reviews)", f"👥 {k['patients']} patients",
                   f"✅ {k['completed']} consultations"])

    ui.stat_row([
        {"label": "Today", "value": k["today"], "icon": "today", "tone": "teal", "sub": "Appointments"},
        {"label": "Upcoming", "value": k["upcoming"], "icon": "event_upcoming", "tone": "indigo", "sub": "Confirmed"},
        {"label": "This month", "value": ui.money(k["earnings_month"]), "icon": "account_balance_wallet", "tone": "green",
         "sub": "Consultation earnings"},
        {"label": "Lifetime", "value": ui.money(k["earnings_total"]), "icon": "savings", "tone": "amber",
         "sub": f"{k['completed']} completed"},
    ])
    st.write("")

    left, right = st.columns([1.25, 1], gap="large")
    with left, ui.card("agenda"):
        st.markdown("#### Today's agenda")
        if not today:
            ui.empty("No consultations today", "Enjoy the breather — or open more slots in Schedule.", "event_available")
        for a in today:
            c1, c2 = st.columns([2.4, 1.2], vertical_alignment="center")
            with c1:
                t = a["scheduled_at"][11:16]
                pills = ui.status_badge(a["status"]) + ui.badge(config.CONSULT_MODES.get(a["mode"], a["mode"]), "indigo")
                if a["status"] == "confirmed":
                    pills += ui.badge(relative(a["scheduled_at"]), "gray")
                ui.html_block(
                    f'<div style="display:flex;gap:14px;align-items:center;">'
                    f'<div style="font-weight:800;color:#0F766E;min-width:52px;">{t}</div>'
                    + ui.person_row(a["patient_name"], a["patient_color"], a.get("reason") or "",
                                    f'<div class="cs-pill-row">{pills}</div>', 42) + "</div>"
                )
            with c2:
                if a["status"] == "confirmed":
                    ok, why = appts.can_join(a)
                    if st.button("Start", key=f"st{a['id']}", type="primary" if ok else "secondary",
                                 icon=":material/play_circle:", width="stretch", help=why):
                        nav.go("consult", consult_appt=a["id"])
                elif a["status"] == "completed":
                    st.caption("✅ Done")
            st.divider()

    with right:
        with ui.card("trend"):
            st.markdown("#### Consultations · last 30 days")
            df = analytics.appointments_daily(30, user["id"])
            if df.empty:
                st.caption("No data yet.")
            else:
                df["status"] = df["status"].str.replace("_", " ").str.title()
                fig = px.bar(df, x="day", y="n", color="status",
                             color_discrete_map={"Completed": "#0D9488", "Confirmed": "#6366F1",
                                                 "Cancelled": "#F43F5E", "No Show": "#94A3B8"})
                fig.update_traces(marker_line_width=0)
                ui.chart(ui.style_fig(fig, 260), key="doc_trend")
        with ui.card("modes"):
            st.markdown("#### Consultation mix")
            m = analytics.mode_split(user["id"])
            if not m.empty:
                m["mode"] = m["mode"].map(config.CONSULT_MODES).fillna(m["mode"])
                fig = px.pie(m, names="mode", values="n", hole=0.65)
                fig.update_traces(textinfo="percent", textposition="inside", insidetextfont=dict(color="#fff"))
                ui.chart(ui.style_fig(fig, 260), key="doc_modes")
        with ui.card("reviews"):
            st.markdown("#### Latest reviews")
            revs = users.doctor_reviews(user["id"], 4)
            if not revs:
                st.caption("No reviews yet.")
            for r in revs:
                st.markdown(f"{'★' * r['rating']}{'☆' * (5 - r['rating'])} · **{ui.esc((r['patient_name'] or 'Patient').split()[0])}** "
                            f"<span class='cs-note'>{nice_date(r['created_at'])}</span>", unsafe_allow_html=True)
                if r["comment"]:
                    st.caption(r["comment"])
