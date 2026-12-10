"""Notification centre."""
from __future__ import annotations

import streamlit as st

import core_comms as comms
import core_nav as nav
import core_ui as ui
from core_timeutil import nice_dt, relative

KIND = {"success": ("green", "check_circle"), "info": ("blue", "info"), "warning": ("amber", "warning"),
        "error": ("red", "error")}


def render() -> None:
    user = nav.require_user()
    ui.page_header("Notifications", "Appointment updates, results and messages.", "notifications")
    items = comms.notifications(user["id"])
    c1, c2, _ = st.columns([1, 1, 3])
    if c1.button("Mark all read", icon=":material/done_all:", width="stretch", disabled=not items):
        comms.mark_notifications_read(user["id"])
        st.rerun()
    if c2.button("Clear all", icon=":material/delete_sweep:", width="stretch", disabled=not items):
        comms.clear_notifications(user["id"])
        st.rerun()
    if not items:
        with ui.card("nempty"):
            ui.empty("You're all caught up", "", "notifications_off")
        return
    with ui.card("nlist"):
        for n in items:
            tone, ic = KIND.get(n["kind"], KIND["info"])
            bg, fg = ui.TONES[tone]
            dot = '<span style="width:8px;height:8px;border-radius:50%;background:#0D9488;display:inline-block;"></span>' \
                if not n["is_read"] else ""
            ui.html_block(
                f'<div style="display:flex;gap:14px;align-items:flex-start;padding:12px 4px;border-bottom:1px solid #EEF2F7;">'
                f'<div style="width:38px;height:38px;border-radius:12px;background:{bg};color:{fg};display:flex;'
                f'align-items:center;justify-content:center;flex:none;">{ui.icon(ic, 20)}</div>'
                f'<div style="flex:1"><div style="display:flex;gap:8px;align-items:center;">'
                f'<b style="color:#0F172A">{ui.esc(n["title"])}</b>{dot}</div>'
                f'<div class="cs-meta">{ui.esc(n["body"] or "")}</div></div>'
                f'<div class="cs-note" title="{ui.esc(nice_dt(n["created_at"]))}">{ui.esc(relative(n["created_at"]))}</div></div>'
            )
    comms.mark_notifications_read(user["id"])
