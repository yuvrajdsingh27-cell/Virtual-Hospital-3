"""Patient appointment manager: join, reschedule, cancel, review."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

import core_appointments as appts
import core_clinical as clinical
import core_config as config
import core_nav as nav
import core_ui as ui
from core_timeutil import nice_dt, now, parse, relative, today


@st.dialog("Reschedule appointment")
def reschedule_dialog(a: dict) -> None:
    user = nav.require_user("patient")
    st.caption(f"Currently: **{nice_dt(a['scheduled_at'])}** with {a['doctor_name']}")
    days = [today() + timedelta(days=i) for i in range(14)]
    first = next((d for d in days if appts.available_slots(a["doctor_id"], d)), days[0])
    day = st.pills("New date", days, default=first, format_func=lambda d: d.strftime("%a %d"), key=f"rs_day_{a['id']}")
    if not day:
        return
    slots = appts.available_slots(a["doctor_id"], day)
    if not slots:
        st.info("No free slots that day.")
        return
    slot = st.pills("New time", slots, format_func=lambda t: t.strftime("%I:%M %p").lstrip("0"), key=f"rs_slot_{a['id']}_{day}")
    if st.button("Confirm new time", type="primary", disabled=slot is None, width="stretch"):
        ok, msg = appts.reschedule(a["id"], user, slot)
        if ok:
            st.toast(msg, icon="📅")
            st.rerun()
        st.error(msg)


@st.dialog("Cancel appointment")
def cancel_dialog(a: dict) -> None:
    user = nav.require_user("patient")
    start = parse(a["scheduled_at"])
    refundable = start - now() >= timedelta(hours=config.REFUND_WINDOW_HOURS)
    st.markdown(f"Cancel your consultation with **{a['doctor_name']}** on **{nice_dt(a['scheduled_at'])}**?")
    if refundable:
        st.success("You're eligible for a full refund.")
    else:
        st.warning(f"Cancellations within {config.REFUND_WINDOW_HOURS} hours of the slot are not refundable.")
    reason = st.selectbox("Reason", ["Feeling better", "Schedule conflict", "Booked by mistake",
                                     "Want a different doctor", "Other"], key=f"cx_r_{a['id']}")
    c1, c2 = st.columns(2)
    if c1.button("Yes, cancel", type="primary", width="stretch"):
        ok, msg = appts.cancel(a["id"], user, reason)
        st.toast(msg, icon="✅" if ok else "⚠️")
        st.rerun()
    if c2.button("Keep appointment", width="stretch"):
        st.rerun()


@st.dialog("Rate your consultation")
def review_dialog(a: dict) -> None:
    user = nav.require_user("patient")
    st.markdown(f"How was your consultation with **{a['doctor_name']}**?")
    stars = st.feedback("stars", key=f"rv_s_{a['id']}")
    comment = st.text_area("Share a few words (optional)", key=f"rv_c_{a['id']}", max_chars=400)
    if st.button("Submit review", type="primary", disabled=stars is None, width="stretch"):
        ok, msg = appts.add_review(a["id"], user["id"], (stars or 0) + 1, comment)
        st.toast(msg, icon="⭐" if ok else "⚠️")
        st.rerun()


@st.dialog("Consultation summary", width="large")
def summary_dialog(a: dict) -> None:
    c = clinical.consultation_for(a["id"])
    ui.html_block(ui.person_row(a["doctor_name"], a["doctor_color"], f"{a['specialty']} · {nice_dt(a['scheduled_at'])}"))
    st.write("")
    if not c:
        st.info("No notes were recorded for this visit.")
        return
    st.markdown(f"**Diagnosis:** {c['diagnosis'] or '—'}")
    if c.get("follow_up_date"):
        st.markdown(f"**Follow-up:** {c['follow_up_date']}")
    with st.expander("Doctor's notes", expanded=True):
        for label, key in (("What you told us", "subjective"), ("Findings", "objective"),
                           ("Assessment", "assessment"), ("Plan", "plan")):
            if c.get(key):
                st.markdown(f"**{label}:** {c[key]}")
    if st.button("Open prescriptions", icon=":material/prescriptions:"):
        nav.go("prescriptions")


def _card(a: dict, reviewed: set[int], scope: str) -> None:
    with ui.card(f"pa-{a['id']}"):
        left, right = st.columns([2.2, 1.3], vertical_alignment="center")
        with left:
            pills = (ui.status_badge(a["status"]) + ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule")
                     + ui.badge(config.CONSULT_MODES.get(a["mode"], a["mode"]), "indigo"))
            if scope == "upcoming":
                pills += ui.badge(relative(a["scheduled_at"]), "gray")
            ui.html_block(ui.person_row(a["doctor_name"], a["doctor_color"], a["specialty"],
                                        f'<div class="cs-pill-row">{pills}</div>', 52))
            if a.get("reason"):
                st.caption(f"📝 {a['reason']}")
            if a["status"] == "cancelled" and a.get("cancel_reason"):
                st.caption(f"Cancelled by {a.get('cancelled_by') or '—'}: {a['cancel_reason']} · Payment {str(a['payment_status']).replace('_', ' ')}")
        with right:
            if scope == "upcoming":
                ok, why = appts.can_join(a)
                if st.button("Join room", key=f"j{a['id']}", type="primary", disabled=not ok, help=why,
                             icon=":material/videocam:", width="stretch"):
                    nav.go("video", active_appt=a["id"])
                b1, b2 = st.columns(2)
                if b1.button("Reschedule", key=f"r{a['id']}", width="stretch"):
                    reschedule_dialog(a)
                if b2.button("Cancel", key=f"c{a['id']}", width="stretch"):
                    cancel_dialog(a)
            elif a["status"] == "completed":
                if st.button("Summary", key=f"s{a['id']}", icon=":material/description:", width="stretch"):
                    summary_dialog(a)
                if a["id"] not in reviewed:
                    if st.button("Rate doctor", key=f"rv{a['id']}", icon=":material/star:", width="stretch"):
                        review_dialog(a)
                else:
                    st.caption("✅ Reviewed")
            if a["status"] != "cancelled":
                if st.button("Message", key=f"m{a['id']}", icon=":material/chat:", width="stretch", type="tertiary"):
                    nav.go("messages", chat_with=a["doctor_id"])


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("My appointments", "Join, reschedule or review your consultations.", "calendar_month")
    upcoming = appts.for_patient(user["id"], "upcoming")
    past = [a for a in appts.for_patient(user["id"], "past") if a["status"] != "cancelled"]
    cancelled = [a for a in appts.for_patient(user["id"]) if a["status"] == "cancelled"]
    reviewed = appts.reviewed_ids(user["id"])

    top = st.columns([4, 1])
    with top[1]:
        if st.button("Book new", type="primary", icon=":material/add:", width="stretch"):
            nav.go("find_doctor")
    t1, t2, t3 = st.tabs([f"Upcoming ({len(upcoming)})", f"Past ({len(past)})", f"Cancelled ({len(cancelled)})"])
    with t1:
        if not upcoming:
            ui.empty("No upcoming appointments", "Book a consultation in under a minute.", "event_available")
        for a in upcoming:
            _card(a, reviewed, "upcoming")
    with t2:
        if not past:
            ui.empty("No past consultations yet", "", "history")
        for a in past:
            _card(a, reviewed, "past")
    with t3:
        if not cancelled:
            ui.empty("No cancellations", "", "event_busy")
        for a in cancelled:
            _card(a, reviewed, "cancelled")
