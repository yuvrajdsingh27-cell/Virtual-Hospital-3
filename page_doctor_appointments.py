"""Doctor appointment list with filters and actions."""
from __future__ import annotations

import streamlit as st

import core_appointments as appts
import core_config as config
import core_nav as nav
import core_ui as ui
from core_timeutil import nice_dt, now, parse, relative


@st.dialog("Cancel appointment")
def cancel_dialog(a: dict) -> None:
    user = nav.require_user("doctor")
    st.markdown(f"Cancel **{a['patient_name']}** on **{nice_dt(a['scheduled_at'])}**? The patient gets a full refund.")
    reason = st.text_input("Reason (shared with the patient)", "Doctor unavailable — please rebook")
    if st.button("Cancel appointment", type="primary", width="stretch"):
        ok, msg = appts.cancel(a["id"], user, reason)
        st.toast(msg)
        st.rerun()


def render() -> None:
    user = nav.require_user("doctor")
    ui.page_header("Appointments", "Your consultation queue — start, reschedule or mark outcomes.", "calendar_month")
    rows = appts.for_doctor(user["id"])
    c1, c2, c3 = st.columns([1.4, 1.4, 2])
    status = c1.multiselect("Status", ["confirmed", "completed", "cancelled", "no_show"], default=["confirmed"],
                            format_func=lambda s: s.replace("_", " ").title())
    when = c2.segmented_control("When", ["Upcoming", "Past", "All"], default="Upcoming")
    q = c3.text_input("Search patient or reason", placeholder="Search…")
    t = now()
    filtered = []
    for a in rows:
        if status and a["status"] not in status:
            continue
        start = parse(a["scheduled_at"])
        if when == "Upcoming" and start < t.replace(hour=0, minute=0):
            continue
        if when == "Past" and start >= t:
            continue
        if q and q.lower() not in (a["patient_name"] + " " + (a["reason"] or "")).lower():
            continue
        filtered.append(a)
    if when == "Upcoming":
        filtered.sort(key=lambda a: a["scheduled_at"])

    st.caption(f"{len(filtered)} appointment(s)")
    if not filtered:
        with ui.card("dempty"):
            ui.empty("Nothing here", "Try a different filter.", "event_busy")
        return

    for a in filtered[:60]:
        with ui.card(f"da-{a['id']}"):
            c1, c2 = st.columns([2.5, 1.3], vertical_alignment="center")
            with c1:
                pills = (ui.status_badge(a["status"]) + ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule")
                         + ui.badge(config.CONSULT_MODES.get(a["mode"], a["mode"]), "indigo"))
                if a["status"] == "confirmed":
                    pills += ui.badge(relative(a["scheduled_at"]), "gray")
                ui.html_block(ui.person_row(a["patient_name"], a["patient_color"], a.get("reason") or "",
                                            f'<div class="cs-pill-row">{pills}</div>', 48))
            with c2:
                if a["status"] == "confirmed":
                    ok, why = appts.can_join(a)
                    if st.button("Start consultation", key=f"go{a['id']}", type="primary", width="stretch",
                                 icon=":material/play_circle:", help=why):
                        nav.go("consult", consult_appt=a["id"])
                    b1, b2 = st.columns(2)
                    if b1.button("Cancel", key=f"cx{a['id']}", width="stretch"):
                        cancel_dialog(a)
                    if b2.button("No-show", key=f"ns{a['id']}", width="stretch",
                                 disabled=parse(a["scheduled_at"]) > now(), help="Available after the start time"):
                        appts.mark_no_show(a["id"], user["id"])
                        st.rerun()
                elif a["status"] == "completed":
                    if st.button("View notes", key=f"vn{a['id']}", width="stretch", icon=":material/clinical_notes:"):
                        nav.go("consult", consult_appt=a["id"])
                if st.button("Message", key=f"msg{a['id']}", width="stretch", type="tertiary", icon=":material/chat:"):
                    nav.go("messages", chat_with=a["patient_id"])
    if len(filtered) > 60:
        st.caption("Showing the first 60 — refine filters to see more.")
