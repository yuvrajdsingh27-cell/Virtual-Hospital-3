"""Doctor's patient panel with history drill-down."""
from __future__ import annotations

import streamlit as st

import core_analytics as analytics
import core_clinical as clinical
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import age_from_dob, nice_date


def render() -> None:
    user = nav.require_user("doctor")
    ui.page_header("My patients", "Everyone you've consulted, with their history at a glance.", "groups")
    df = analytics.doctor_patients(user["id"])
    if df.empty:
        with ui.card("pempty"):
            ui.empty("No patients yet", "", "group_off")
        return
    df["age"] = df["dob"].map(age_from_dob)
    q = st.text_input("Search", placeholder="Search by name, city or condition", label_visibility="collapsed")
    if q:
        ql = q.lower()
        df = df[df.apply(lambda r: ql in f"{r['full_name']} {r['city']} {r['chronic_conditions']}".lower(), axis=1)]

    ui.stat_row([
        {"label": "Patients", "value": len(df), "icon": "groups", "tone": "teal"},
        {"label": "Repeat patients", "value": int((df["visits"] > 1).sum()), "icon": "autorenew", "tone": "indigo"},
        {"label": "With upcoming visit", "value": int(df["next_visit"].notna().sum()), "icon": "event_upcoming", "tone": "amber"},
    ])
    st.write("")
    with ui.card("ptable"):
        event = st.dataframe(
            df[["full_name", "age", "gender", "city", "blood_group", "chronic_conditions", "visits", "last_visit", "next_visit"]],
            hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="pt_table",
            column_config={
                "full_name": "Patient", "age": "Age", "gender": "Sex", "city": "City", "blood_group": "Blood",
                "chronic_conditions": "Conditions", "visits": st.column_config.NumberColumn("Visits"),
                "last_visit": "Last visit", "next_visit": "Next visit",
            },
        )
        st.caption("Select a row to open the patient's history.")
    sel = event.selection.rows if event and hasattr(event, "selection") else []
    if sel:
        pid = int(df.iloc[sel[0]]["id"])
        p = users.patient_profile(pid)
        with ui.card("pdetail"):
            c1, c2 = st.columns([2, 1], vertical_alignment="center")
            with c1:
                ui.html_block(ui.person_row(p["full_name"], p.get("avatar_color"),
                                            f"{p.get('age') or '—'} yrs · {p.get('gender') or '—'} · {p.get('city') or ''}",
                                            ui.badge(f"Allergy: {p['allergies']}", "red") if p.get("allergies") else "", 52))
            with c2:
                if st.button("Message", icon=":material/chat:", width="stretch"):
                    nav.go("messages", chat_with=pid)
            for h in clinical.history(pid, 10):
                with st.expander(f"{nice_date(h['scheduled_at'])} · {h['diagnosis'] or '—'} · {h['doctor_name']}"):
                    for label, key in (("Subjective", "subjective"), ("Assessment", "assessment"), ("Plan", "plan")):
                        if h.get(key):
                            st.markdown(f"**{label}:** {h[key]}")
