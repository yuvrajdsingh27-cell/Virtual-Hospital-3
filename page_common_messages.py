"""Secure doctor–patient messaging."""
from __future__ import annotations

import streamlit as st

import core_comms as comms
import core_config as config
import core_nav as nav
import core_ui as ui
from core_timeutil import nice_dt, relative


def render() -> None:
    user = nav.require_user()
    ui.page_header("Messages", "Secure conversations with your care team.", "forum")
    people = comms.contacts(user)
    if not people:
        with ui.card("mempty"):
            ui.empty("No conversations yet",
                     "You can message anyone you've had an appointment with.", "chat_bubble")
        return

    ids = [p["id"] for p in people]
    wanted = st.session_state.pop("chat_with", None)
    if wanted in ids:
        st.session_state["chat_sel"] = wanted
    if st.session_state.get("chat_sel") not in ids:
        st.session_state["chat_sel"] = ids[0]

    left, right = st.columns([1, 2.2], gap="large")
    with left, ui.card("contacts"):
        st.markdown("#### Conversations")
        q = st.text_input("Search", placeholder="Search people", label_visibility="collapsed", key="msg_q")
        shown = [p for p in people if q.lower() in p["full_name"].lower()] if q else people
        for p in shown:
            label = p["full_name"]
            if p["unread"]:
                label += f"  ·  🔵 {p['unread']}"
            sub = (p.get("specialty") or "Patient") if user["role"] == "patient" else "Patient"
            active = st.session_state["chat_sel"] == p["id"]
            if st.button(label, key=f"ct_{p['id']}", width="stretch", type="primary" if active else "secondary",
                         help=f"{sub} · {relative(p['last_at']) if p['last_at'] else 'no messages yet'}"):
                st.session_state["chat_sel"] = p["id"]
                st.rerun()

    other = next(p for p in people if p["id"] == st.session_state["chat_sel"])
    comms.mark_conversation_read(user["id"], other["id"])
    with right, ui.card("thread"):
        sub = other.get("specialty") or "Patient"
        ui.html_block(ui.person_row(other["full_name"], other["avatar_color"], sub,
                                    f'<div class="cs-pill-row">{ui.badge("Secure chat", "green", "lock")}</div>', 46))
        box = st.container(height=440, border=False)
        with box:
            msgs = comms.conversation(user["id"], other["id"])
            if not msgs:
                st.caption("Say hello 👋 — messages are visible only to you two.")
            for m in msgs:
                mine = m["sender_id"] == user["id"]
                with st.chat_message("user" if mine else "assistant", avatar="🙂" if mine else ("🩺" if other["role"] == "doctor" else "🧑")):
                    st.markdown(m["body"])
                    st.caption(nice_dt(m["created_at"]) + ("  ·  ✓✓" if mine and m["is_read"] else ""))
        prompt = st.chat_input(f"Message {other['full_name'].split()[0] if other['role'] == 'patient' else other['full_name']}…",
                               key="chat_box")
        if prompt:
            comms.send_message(user["id"], other["id"], prompt)
            comms.notify(other["id"], f"New message from {user['full_name']}", prompt[:120], "info")
            st.rerun()
        st.caption(f"Messages are for non-urgent questions. For emergencies call {config.EMERGENCY_NUMBER}.")
