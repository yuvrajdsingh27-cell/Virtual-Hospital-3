"""E-prescriptions with PDF download and a medication schedule view."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import core_clinical as clinical
import core_nav as nav
import core_pdf as pdf
import core_ui as ui
import core_users as users
from core_timeutil import nice_date, nice_dt

def _schedule(meds: list[dict]) -> pd.DataFrame:
    rows = []
    for m in meds:
        f = (m.get("frequency") or "").lower() + " " + (m.get("instructions") or "").lower()
        rows.append({
            "Medicine": m["medicine"],
            "Dose": m["dosage"],
            "Frequency": m["frequency"],
            "🌅 Morning": "✓" if any(k in f for k in ("once daily", "twice", "3 times", "morning", "breakfast")) else "",
            "☀️ Afternoon": "✓" if any(k in f for k in ("3 times", "lunch", "afternoon")) else "",
            "🌙 Night": "✓" if any(k in f for k in ("night", "bed", "twice", "3 times")) else "",
            "For": m["duration"],
            "Prescribed by": m["doctor_name"],
        })
    return pd.DataFrame(rows)


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("Prescriptions", "E-prescriptions issued after your consultations, ready to download.", "prescriptions")
    profile = users.patient_profile(user["id"])
    rxs = clinical.prescriptions_for_patient(user["id"])
    active = clinical.active_medications(user["id"])

    if active:
        with ui.card("sched"):
            st.markdown("#### Today's medicine schedule")
            st.caption("Built from prescriptions issued in the last 30 days. Always follow your doctor's exact instructions.")
            st.dataframe(_schedule(active), hide_index=True, width="stretch")

    q = st.text_input("Search", placeholder="Search by medicine, diagnosis or doctor", label_visibility="collapsed")
    if q:
        ql = q.lower()
        rxs = [r for r in rxs if ql in (r["diagnosis"] or "").lower() or ql in r["doctor_name"].lower()
               or any(ql in (i["medicine"] or "").lower() for i in r["items"])]
    if not rxs:
        with ui.card("rxempty"):
            ui.empty("No prescriptions found", "They appear here automatically after each consultation.", "prescriptions")
        return

    for rx in rxs:
        with ui.card(f"rx-{rx['id']}"):
            c1, c2 = st.columns([3, 1.2], vertical_alignment="center")
            with c1:
                ui.html_block(ui.person_row(
                    rx["doctor_name"], None, f"{rx['specialty']} · {nice_dt(rx.get('scheduled_at') or rx['created_at'])}",
                    f'<div class="cs-pill-row">{ui.badge("RX-" + str(rx["id"]).zfill(6), "gray")}'
                    f'{ui.badge(rx["diagnosis"] or "—", "teal", "diagnosis")}'
                    f'{ui.badge(str(len(rx["items"])) + " medicine(s)", "indigo", "medication")}</div>', 48))
            with c2:
                st.download_button("Download PDF", pdf.prescription_pdf(rx, profile),
                                   f"prescription_RX{rx['id']:06d}.pdf", "application/pdf", key=f"rxdl{rx['id']}",
                                   icon=":material/picture_as_pdf:", type="primary", width="stretch")
            with st.expander("Medicines & advice"):
                if rx["items"]:
                    st.dataframe(pd.DataFrame(rx["items"]).rename(columns=str.title), hide_index=True, width="stretch")
                if rx.get("advice"):
                    st.info(f"**Advice:** {rx['advice']}")
                st.caption(f"Issued {nice_date(rx['created_at'])} · Reg. no. {rx.get('license_no') or '—'}")
