"""Doctor consultation workspace: video, patient chart, SOAP notes and e-prescription."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core_appointments as appts
import core_clinical as clinical
import core_config as config
import core_nav as nav
import core_pdf as pdf
import core_ui as ui
import core_users as users
from core_seed import MEDS
from core_timeutil import nice_date, nice_dt, now, parse
from page_common_video import embed, room_url
from page_patient_records import preview

FREQ = ["Once daily", "Twice daily", "3 times a day", "4 times a day", "Once at night", "Once weekly", "SOS / as needed"]
EMPTY_ROW = {"medicine": "", "dosage": "", "frequency": "Once daily", "duration": "", "instructions": ""}


def _apply_editor(base: list[dict], state: dict | None) -> list[dict]:
    """Rebuild the current rows of a data_editor from its base data and its edit state."""
    rows = [dict(r) for r in base]
    if not state:
        return rows
    for idx, changes in (state.get("edited_rows") or {}).items():
        i = int(idx)
        if 0 <= i < len(rows):
            rows[i].update(changes)
    deleted = {int(i) for i in (state.get("deleted_rows") or [])}
    rows = [r for i, r in enumerate(rows) if i not in deleted]
    rows += [{**EMPTY_ROW, **added} for added in (state.get("added_rows") or [])]
    return rows


def _quick_add(appt_id: int, templates: list[tuple]) -> None:
    """on_change callback for the quick-add pills: append the template and reset the editor."""
    pick = st.session_state.get(f"qa_{appt_id}")
    if not pick:
        return
    rows_key, ver_key = f"rx_rows_{appt_id}", f"rx_ver_{appt_id}"
    editor_key = f"rx_editor_{appt_id}_{st.session_state.get(ver_key, 0)}"
    rows = _apply_editor(st.session_state.get(rows_key, []), st.session_state.get(editor_key))
    rows = [r for r in rows if str(r.get("medicine") or "").strip()]
    t = next(x for x in templates if x[0] == pick)
    rows.append({"medicine": t[0], "dosage": t[1], "frequency": t[2], "duration": t[3], "instructions": t[4]})
    st.session_state[rows_key] = rows
    st.session_state[ver_key] = st.session_state.get(ver_key, 0) + 1
    st.session_state[f"qa_{appt_id}"] = None


@st.dialog("Patient record", width="large")
def record_dialog(record_id: int, patient_id: int) -> None:
    rec = clinical.record_blob(record_id, patient_id)
    if rec:
        st.markdown(f"**{rec['title']}** · {rec['category']} · {nice_date(rec['uploaded_at'])}")
        preview(rec)


def _chart(a: dict) -> None:
    p = users.patient_profile(a["patient_id"])
    with ui.card("chart"):
        st.markdown("#### Patient chart")
        if p.get("allergies"):
            ui.html_block(ui.badge(f"Allergy: {p['allergies']}", "red", "warning"))
        ui.html_block(ui.kv("Age / sex", f"{p.get('age') or '—'} / {p.get('gender') or '—'}")
                      + ui.kv("Blood group", p.get("blood_group")) + ui.kv("BMI", p.get("bmi"))
                      + ui.kv("Conditions", p.get("chronic_conditions") or "None reported")
                      + ui.kv("Current meds", p.get("current_medications") or "None reported")
                      + ui.kv("Emergency contact", p.get("emergency_contact")))
    df = clinical.vitals_frame(a["patient_id"], days=90)
    with ui.card("cvitals"):
        st.markdown("#### Vitals · 90 days")
        if df.empty:
            st.caption("No readings shared.")
        else:
            bp = df.dropna(subset=["systolic"])
            if not bp.empty:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=bp["recorded_at"], y=bp["systolic"], name="Sys", line=dict(width=2.5, shape="spline")))
                fig.add_trace(go.Scatter(x=bp["recorded_at"], y=bp["diastolic"], name="Dia", line=dict(width=2.5, shape="spline")))
                ui.chart(ui.style_fig(fig, 200), key="c_bp")
            latest = clinical.latest_vitals(a["patient_id"])
            fmt = lambda v, unit: f"{v:g} {unit}" if v is not None else "—"  # noqa: E731
            ui.html_block(ui.kv("Heart rate", fmt(latest["heart_rate"], "bpm")) + ui.kv("SpO₂", fmt(latest["spo2"], "%"))
                          + ui.kv("Glucose", fmt(latest["glucose"], "mg/dL")) + ui.kv("Weight", fmt(latest["weight"], "kg")))
    with ui.card("chist"):
        st.markdown("#### Previous visits")
        hist = [h for h in clinical.history(a["patient_id"], 8) if h["appointment_id"] != a["id"]]
        if not hist:
            st.caption("First consultation on the platform.")
        for h in hist:
            with st.expander(f"{nice_date(h['scheduled_at'])} · {h['specialty']} · {h['diagnosis'] or '—'}"):
                st.caption(f"{h['doctor_name']} — {h.get('reason') or ''}")
                if h.get("plan"):
                    st.markdown(f"**Plan:** {h['plan']}")
    with ui.card("crec"):
        st.markdown("#### Shared records")
        recs = clinical.records(a["patient_id"])
        if not recs:
            st.caption("No documents uploaded.")
        for r in recs[:8]:
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            c1.markdown(f"📄 **{ui.esc(r['title'])}**  \n<span class='cs-note'>{ui.esc(r['category'])} · {nice_date(r['uploaded_at'])}</span>",
                        unsafe_allow_html=True)
            if c2.button("Open", key=f"or{r['id']}", width="stretch"):
                record_dialog(r["id"], a["patient_id"])


def _completed_view(a: dict) -> None:
    c = clinical.consultation_for(a["id"])
    with ui.card("done"):
        st.success("This consultation is complete. Notes and prescription were shared with the patient.")
        if c:
            st.markdown(f"**Diagnosis:** {c['diagnosis'] or '—'}")
            for label, key in (("Subjective", "subjective"), ("Objective", "objective"),
                               ("Assessment", "assessment"), ("Plan", "plan")):
                if c.get(key):
                    st.markdown(f"**{label}:** {c[key]}")
            if c.get("follow_up_date"):
                st.markdown(f"**Follow-up:** {c['follow_up_date']}")
        rxs = [r for r in clinical.prescriptions_for_patient(a["patient_id"]) if r["appointment_id"] == a["id"]]
        for rx in rxs:
            st.dataframe(pd.DataFrame(rx["items"]).rename(columns=str.title), hide_index=True, width="stretch")
            st.download_button("Download prescription PDF", pdf.prescription_pdf(rx, users.patient_profile(a["patient_id"])),
                               f"prescription_RX{rx['id']:06d}.pdf", "application/pdf", icon=":material/picture_as_pdf:",
                               key=f"rxpdf{rx['id']}")


def _notes(a: dict, user: dict) -> None:
    key = f"rx_rows_{a['id']}"
    st.session_state.setdefault(key, [dict(EMPTY_ROW)])
    ver = st.session_state.setdefault(f"rx_ver_{a['id']}", 0)
    start = parse(a["scheduled_at"])
    early = now() < start - timedelta(minutes=15)

    with ui.card("soap"):
        st.markdown("#### Clinical notes (SOAP)")
        c1, c2 = st.columns(2)
        subj = c1.text_area("Subjective — history & complaints", a.get("reason") or "", height=110, key=f"s_{a['id']}")
        obj = c2.text_area("Objective — findings / vitals on call", height=110, key=f"o_{a['id']}",
                           placeholder="e.g. Alert, no distress. BP shared: 128/82. Throat congested.")
        c3, c4 = st.columns(2)
        assess = c3.text_area("Assessment", height=90, key=f"a_{a['id']}")
        plan = c4.text_area("Plan", height=90, key=f"p_{a['id']}", placeholder="Investigations, referrals, lifestyle advice")
        diagnosis = st.text_input("Diagnosis *", key=f"dx_{a['id']}", placeholder="e.g. Acute pharyngitis")

    with ui.card("rx"):
        st.markdown("#### e-Prescription")
        templates = MEDS.get(a["specialty"], []) + MEDS["General Physician"][:1]
        freq_options = list(dict.fromkeys(FREQ + [t[2] for t in templates]
                                          + [r.get("frequency") for r in st.session_state[key] if r.get("frequency")]))
        edited = st.data_editor(
            pd.DataFrame(st.session_state[key], columns=list(EMPTY_ROW)),
            key=f"rx_editor_{a['id']}_{ver}",
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                "medicine": st.column_config.TextColumn("Medicine & strength", required=True, width="medium"),
                "dosage": st.column_config.TextColumn("Dose", width="small"),
                "frequency": st.column_config.SelectboxColumn("Frequency", options=freq_options, width="medium"),
                "duration": st.column_config.TextColumn("Duration", width="small"),
                "instructions": st.column_config.TextColumn("Instructions", width="medium"),
            },
        )
        names = list(dict.fromkeys(t[0] for t in templates))
        st.pills("Quick add", names, key=f"qa_{a['id']}", help="Tap to add a common medicine for your specialty",
                 on_change=_quick_add, args=(a["id"], templates))
        advice = st.text_area("Advice for the patient", key=f"adv_{a['id']}", height=80,
                              placeholder="Diet, activity, warning signs to watch for…")
        c1, c2 = st.columns(2)
        fu_on = c1.toggle("Schedule a follow-up", key=f"fu_on_{a['id']}")
        fu = c2.date_input("Follow-up date", value=now().date() + timedelta(days=14), key=f"fu_{a['id']}",
                           disabled=not fu_on, min_value=now().date())

    p = users.patient_profile(a["patient_id"])
    allergy = (p.get("allergies") or "").lower()
    meds = [r for r in edited.to_dict("records") if str(r.get("medicine") or "").strip()]
    if allergy and any(any(word.strip() and word.strip() in str(m["medicine"]).lower()
                           for word in allergy.split(",")) for m in meds):
        st.error(f"⚠️ A prescribed medicine may conflict with the patient's recorded allergy: **{p['allergies']}**")

    if early:
        st.info(f"You can complete this consultation from 15 minutes before the slot ({nice_dt(a['scheduled_at'])}).")
    if st.button("Complete consultation & send to patient", type="primary", icon=":material/send:", width="stretch",
                 disabled=early):
        if not diagnosis.strip():
            st.error("Diagnosis is required.")
            return
        rx_id = clinical.complete_consultation(
            a, {"subjective": subj, "objective": obj, "assessment": assess, "plan": plan}, diagnosis.strip(),
            meds, advice, fu.isoformat() if fu_on and fu else None)
        st.session_state.pop(key, None)
        st.session_state.pop(f"rx_ver_{a['id']}", None)
        st.toast("Consultation completed and shared with the patient." + (" Prescription issued." if rx_id else ""), icon="✅")
        st.rerun()


def render() -> None:
    user = nav.require_user("doctor")
    ui.page_header("Consultation room", "Video, patient chart, notes and e-prescription in one workspace.", "clinical_notes")
    rows = [a for a in appts.for_doctor(user["id"]) if a["status"] in ("confirmed", "completed")]
    if not rows:
        with ui.card("cempty"):
            ui.empty("No consultations yet", "Booked appointments will show up here.", "clinical_notes")
        return
    upcoming = sorted([a for a in rows if a["status"] == "confirmed"], key=lambda a: a["scheduled_at"])
    recent = [a for a in rows if a["status"] == "completed"][:25]
    options = upcoming + recent
    ids = [a["id"] for a in options]
    wanted = st.session_state.get("consult_appt")
    sel = st.selectbox(
        "Appointment", ids, index=ids.index(wanted) if wanted in ids else 0,
        format_func=lambda i: next(
            f"{'🟢' if a['status'] == 'confirmed' else '✅'} {nice_dt(a['scheduled_at'])} · {a['patient_name']} · {a.get('reason') or ''}"[:110]
            for a in options if a["id"] == i),
    )
    st.session_state["consult_appt"] = sel
    a = appts.get(sel)
    if not a or a["doctor_id"] != user["id"]:   # never show or edit another doctor's consultation
        st.error("You don't have access to this consultation.")
        st.stop()

    pills = (ui.status_badge(a["status"]) + ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule")
             + ui.badge(config.CONSULT_MODES.get(a["mode"], a["mode"]), "indigo"))
    top1, top2 = st.columns([2.2, 1], vertical_alignment="center")
    with top1:
        ui.html_block(ui.person_row(a["patient_name"], a["patient_color"], a.get("reason") or "",
                                    f'<div class="cs-pill-row">{pills}</div>', 56))
    with top2:
        if a["status"] == "confirmed" and a["mode"] != "chat":
            ok, why = appts.can_join(a)
            url = room_url(a["room_id"], f"{user['full_name']} ({a['specialty']})")
            st.link_button("Open video in new tab", url, icon=":material/videocam:", type="primary", width="stretch",
                           disabled=not ok, help=why)
            show_video = st.toggle("Show video here", key=f"cv_{a['id']}", disabled=not ok)
        else:
            show_video = False
        if st.button("Message patient", icon=":material/chat:", width="stretch", type="tertiary"):
            nav.go("messages", chat_with=a["patient_id"])
    if show_video:
        embed(room_url(a["room_id"], f"{user['full_name']} ({a['specialty']})"), 520)

    left, right = st.columns([1.7, 1], gap="large")
    with left:
        if a["status"] == "completed":
            _completed_view(a)
        else:
            _notes(a, user)
    with right:
        _chart(a)
