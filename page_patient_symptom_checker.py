"""Symptom triage and optional AI health assistant."""
from __future__ import annotations

import streamlit as st

import core_ai as ai
import core_config as config
import core_nav as nav
import core_triage as triage
import core_ui as ui
import core_users as users


def _triage_tab(user: dict) -> None:
    prof = users.patient_profile(user["id"])
    with ui.card("triage_form"):
        st.markdown("#### 1 · Any of these right now?")
        st.caption("These need emergency care, not an online consultation.")
        red = st.pills("Red flags", list(triage.RED_FLAGS), selection_mode="multi", key="tr_red",
                       label_visibility="collapsed")
        st.markdown("#### 2 · What are you feeling?")
        symptoms = st.multiselect("Symptoms", sorted(triage.SYMPTOMS), key="tr_sym",
                                  placeholder="Start typing… e.g. fever, cough, rash")
        c1, c2, c3 = st.columns(3)
        age = c1.number_input("Age", 0, 110, int(prof.get("age") or 30), key="tr_age")
        days = c2.number_input("For how many days?", 0, 365, 1, key="tr_days")
        severity = c3.slider("How bad is it? (1–10)", 1, 10, 4, key="tr_sev")
        c4, c5 = st.columns(2)
        pregnant = c4.checkbox("Currently pregnant", key="tr_preg")
        chronic = c5.checkbox("I have a long-term condition (diabetes, heart, lung, kidney…)",
                              value=bool(prof.get("chronic_conditions")), key="tr_chronic")
        go = st.button("Check my symptoms", type="primary", icon=":material/psychology_alt:", width="stretch",
                       disabled=not (red or symptoms))

    if go:
        st.session_state["triage_result"] = triage.assess(symptoms, red or [], int(age), int(days), int(severity),
                                                          pregnant, chronic)
    res: triage.TriageResult | None = st.session_state.get("triage_result")
    if not res:
        return

    st.write("")
    icon_name = {"emergency": "emergency", "urgent": "priority_high", "soon": "schedule",
                 "routine": "event_available", "self_care": "spa"}[res.level]
    ui.alert(res.title, "", res.tone, icon_name)
    st.markdown(res.message)
    if res.level == "emergency":
        for f in res.red_flags:
            st.markdown(f"- 🚨 {f}")
        st.link_button(f"Call {config.EMERGENCY_NUMBER}", f"tel:{config.EMERGENCY_NUMBER}", type="primary",
                       icon=":material/call:")
        return

    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1, ui.card("tr_spec"):
        st.markdown("#### Recommended specialist")
        ui.html_block(f'<div style="font-size:1.4rem;font-weight:800;color:#0F766E;">'
                      f'{config.SPECIALTY_ICONS.get(res.specialty, "")} {ui.esc(res.specialty)}</div>')
        if res.alternatives:
            st.caption("Also relevant: " + ", ".join(res.alternatives))
        if res.reasons:
            st.caption("Why this urgency: " + ", ".join(res.reasons))
        if st.button(f"Book a {res.specialty}", type="primary", icon=":material/calendar_add_on:", width="stretch"):
            nav.go("find_doctor", find_specialty=res.specialty)
    with c2, ui.card("tr_care"):
        st.markdown("#### Meanwhile, at home")
        for tip in res.self_care or ["Rest and stay hydrated."]:
            st.markdown(f"- {tip}")
        st.caption("Seek urgent care if symptoms suddenly get worse.")


def _ai_tab(user: dict) -> None:
    if not ai.enabled():
        with ui.card("ai_off"):
            ui.empty("AI assistant is not switched on",
                     "Add ANTHROPIC_API_KEY to .streamlit/secrets.toml (or Streamlit Cloud → Settings → Secrets) to enable it.",
                     "smart_toy")
            st.code('ANTHROPIC_API_KEY = "sk-ant-..."\n# optional\nANTHROPIC_MODEL = "claude-sonnet-5-5"', language="toml")
        return

    prof = users.patient_profile(user["id"])
    context = (f"age {prof.get('age')}, sex {prof.get('gender')}, conditions: {prof.get('chronic_conditions') or 'none'}, "
               f"allergies: {prof.get('allergies') or 'none'}")
    share = st.toggle("Share my age, conditions and allergies with the assistant", value=True, key="ai_share")
    history = st.session_state.setdefault("ai_history", [])
    box = st.container(height=460, border=True)
    with box:
        if not history:
            with st.chat_message("assistant", avatar="🩺"):
                st.markdown("Hi! I can explain symptoms, lab values and medical terms, and suggest which specialist to see. "
                            "I can't diagnose or prescribe. What's on your mind?")
        for m in history:
            with st.chat_message(m["role"], avatar="🩺" if m["role"] == "assistant" else "🙂"):
                st.markdown(m["content"])
    c1, c2 = st.columns([5, 1])
    if c2.button("Clear", width="stretch"):
        st.session_state["ai_history"] = []
        st.rerun()
    prompt = st.chat_input("Ask about a symptom, report value or medicine…")
    if prompt:
        history.append({"role": "user", "content": prompt})
        with box:
            with st.chat_message("user", avatar="🙂"):
                st.markdown(prompt)
            with st.chat_message("assistant", avatar="🩺"), st.spinner("Thinking…"):
                try:
                    reply = ai.ask(history, context if share else "")
                except Exception as exc:  # network / auth errors are shown, not raised
                    history.pop()
                    st.error(str(exc))
                    return
                st.markdown(reply)
        history.append({"role": "assistant", "content": reply})


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("Symptom checker", "Find out how urgent it is and which specialist to see.", "psychology_alt")
    st.caption("⚕️ This tool gives guidance, not a diagnosis. If you feel very unwell, call "
               f"**{config.EMERGENCY_NUMBER}**.")
    t1, t2 = st.tabs(["🧭 Smart triage", "🤖 AI health assistant"])
    with t1:
        _triage_tab(user)
    with t2:
        _ai_tab(user)
