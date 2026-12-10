"""Secure video consultation room (Jitsi-compatible), shared by patients and doctors."""
from __future__ import annotations

import re
from urllib.parse import quote

import streamlit as st

import core_appointments as appts
import core_clinical as clinical
import core_comms as comms
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_security import new_token
from core_timeutil import nice_dt, relative


def room_url(room: str, display_name: str) -> str:
    params = [
        f'userInfo.displayName="{quote(display_name)}"',
        "config.prejoinConfig.enabled=true",
        "config.disableDeepLinking=true",
        f'config.subject="{quote(config.APP_NAME + " consultation")}"',
    ]
    return f"{config.VIDEO_BASE_URL.rstrip('/')}/{room}#" + "&".join(params)


def embed(url: str, height: int = 640) -> None:
    if hasattr(st, "iframe"):
        st.iframe(url, height=height)
    else:  # older Streamlit
        import streamlit.components.v1 as components

        components.iframe(url, height=height)


def _device_check(user: dict) -> None:
    st.markdown("#### Test your camera & microphone")
    st.caption("Opens a private room only you can see. Allow camera and microphone access when your browser asks.")
    if "device_room" not in st.session_state:
        brand = re.sub(r"[^A-Za-z0-9]", "", config.APP_NAME)
        st.session_state["device_room"] = f"{brand}-check-{re.sub(r'[^A-Za-z0-9]', '', new_token(8))}"
    url = room_url(st.session_state["device_room"], user["full_name"])
    c1, c2 = st.columns(2)
    show = c1.toggle("Show test room here", key="device_toggle")
    c2.link_button("Open in new tab", url, icon=":material/open_in_new:", width="stretch")
    if show:
        embed(url, 520)


def render() -> None:
    user = nav.require_user()
    ui.page_header("Video consultation", "Private, encrypted video rooms that open 15 minutes before your slot.", "video_call")

    if user["role"] == "doctor":
        rows = appts.for_doctor(user["id"], "upcoming")
    else:
        rows = appts.for_patient(user["id"], "upcoming")
    rows = [r for r in rows if r["status"] == "confirmed"]

    if not rows:
        ui.empty("No confirmed consultations", "Your upcoming video rooms will appear here.", "videocam_off")
        with ui.card("devcheck"):
            _device_check(user)
        return

    ids = [r["id"] for r in rows]
    default = st.session_state.get("active_appt")
    index = ids.index(default) if default in ids else 0
    other_name = (lambda r: r["patient_name"]) if user["role"] == "doctor" else (lambda r: r["doctor_name"])
    sel = st.selectbox(
        "Consultation",
        ids,
        index=index,
        format_func=lambda i: next(f"{nice_dt(r['scheduled_at'])} · {other_name(r)} · {r['specialty']}" for r in rows if r["id"] == i),
    )
    st.session_state["active_appt"] = sel
    a = next(r for r in rows if r["id"] == sel)
    ok, why = appts.can_join(a)

    main, side = st.columns([2.3, 1], gap="large")
    with main:
        with ui.card("room"):
            name = other_name(a)
            color = a["patient_color"] if user["role"] == "doctor" else a["doctor_color"]
            pills = (ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule") + ui.badge(relative(a["scheduled_at"]), "gray")
                     + ui.badge("Room open" if ok else "Room closed", "green" if ok else "amber", "lock"))
            ui.html_block(ui.person_row(name, color, a["specialty"] if user["role"] == "patient" else (a.get("reason") or ""),
                                        f'<div class="cs-pill-row">{pills}</div>', 52))
            st.write("")
            if a["mode"] == "chat":
                st.info("This is a chat consultation — continue in Messages.")
                other_id = a["patient_id"] if user["role"] == "doctor" else a["doctor_id"]
                if st.button("Open chat", type="primary", icon=":material/chat:"):
                    nav.go("messages", chat_with=other_id)
            elif not ok:
                st.warning(why)
            else:
                display = user["full_name"] if user["role"] == "patient" else f"{user['full_name']} ({a['specialty']})"
                url = room_url(a["room_id"], display)
                c1, c2 = st.columns([1, 1])
                inside = c1.toggle("Start call in this page", key=f"in_room_{a['id']}", value=False)
                c2.link_button("Open in new tab (recommended)", url, icon=":material/open_in_new:", width="stretch",
                               type="primary")
                if inside:
                    embed(url, 640)
                    st.caption("Tip: if the embedded call asks you to sign in or ends after 5 minutes, use "
                               "“Open in new tab” — public meet.jit.si limits embedded calls. See README for production video.")
                else:
                    ui.empty("Ready when you are", "Start the call here or in a new tab. Audio-only? Just turn your camera off.",
                             "video_chat")

    with side:
        if user["role"] == "doctor":
            p = users.patient_profile(a["patient_id"])
            with ui.card("pt"):
                st.markdown("#### Patient")
                ui.html_block(ui.kv("Age / sex", f"{p.get('age') or '—'} / {p.get('gender') or '—'}")
                              + ui.kv("Blood group", p.get("blood_group")) + ui.kv("Allergies", p.get("allergies") or "None")
                              + ui.kv("Conditions", p.get("chronic_conditions") or "None"))
                latest = clinical.latest_vitals(a["patient_id"])
                if latest.get("systolic"):
                    st.caption(f"Last BP {int(latest['systolic'])}/{int(latest['diastolic'] or 0)} · "
                               f"HR {latest.get('heart_rate') or '—'} · SpO₂ {latest.get('spo2') or '—'}%")
                if st.button("Open consultation notes", type="primary", icon=":material/clinical_notes:", width="stretch"):
                    nav.go("consult", consult_appt=a["id"])
        else:
            with ui.card("prep"):
                st.markdown("#### Before you join")
                for item in ["Find a quiet, well-lit spot", "Keep recent reports and medicines handy",
                             "Note your symptoms and questions", "Use headphones for better audio"]:
                    st.markdown(f"✅ {item}")
                if st.button("Upload a report", icon=":material/upload_file:", width="stretch"):
                    nav.go("records")
        with ui.card("quickmsg"):
            st.markdown("#### Quick message")
            other_id = a["patient_id"] if user["role"] == "doctor" else a["doctor_id"]
            with st.form(f"qm_{a['id']}", clear_on_submit=True, border=False):
                body = st.text_input("Message", placeholder="e.g. Joining in 2 minutes", label_visibility="collapsed")
                if st.form_submit_button("Send", icon=":material/send:", width="stretch"):
                    comms.send_message(user["id"], other_id, body)
                    comms.notify(other_id, f"Message from {user['full_name']}", body[:120], "info")
                    st.toast("Message sent", icon="✉️")

    with st.expander("Test camera & microphone"):
        _device_check(user)
