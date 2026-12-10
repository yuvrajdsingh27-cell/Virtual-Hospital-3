"""Vitals logging, trend charts with reference ranges, and history export."""
from __future__ import annotations

from datetime import datetime

import plotly.graph_objects as go
import streamlit as st

import core_clinical as clinical
import core_nav as nav
import core_ui as ui
from core_timeutil import nice_dt, now


def _log_form(user: dict) -> None:
    with ui.card("vlog"):
        st.markdown("#### Log a reading")
        with st.form("vitals_form", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            d = c1.date_input("Date", value=now().date(), max_value=now().date())
            t = c2.time_input("Time", value=now().time().replace(second=0, microsecond=0))
            c3, c4, c5 = st.columns(3)
            sys_ = c3.number_input("Systolic (mmHg)", 50, 260, value=None, placeholder="120")
            dia = c4.number_input("Diastolic (mmHg)", 30, 160, value=None, placeholder="80")
            hr = c5.number_input("Heart rate (bpm)", 25, 220, value=None, placeholder="72")
            c6, c7, c8, c9 = st.columns(4)
            glu = c6.number_input("Glucose (mg/dL)", 30.0, 600.0, value=None, placeholder="95")
            spo2 = c7.number_input("SpO₂ (%)", 50, 100, value=None, placeholder="98")
            temp = c8.number_input("Temp (°C)", 33.0, 43.0, value=None, step=0.1, placeholder="36.8")
            wt = c9.number_input("Weight (kg)", 2.0, 300.0, value=None, step=0.1, placeholder="70")
            notes = st.text_input("Notes", placeholder="e.g. after morning walk, before breakfast")
            if st.form_submit_button("Save reading", type="primary", icon=":material/save:", width="stretch"):
                vals = dict(systolic=sys_, diastolic=dia, heart_rate=hr, glucose=glu, spo2=spo2, temperature=temp, weight=wt)
                if all(v is None for v in vals.values()):
                    st.error("Enter at least one value.")
                elif (sys_ is None) != (dia is None):
                    st.error("Enter both systolic and diastolic values for blood pressure.")
                elif sys_ is not None and dia is not None and dia >= sys_:
                    st.error("Diastolic must be lower than systolic.")
                else:
                    clinical.add_vitals(user["id"], datetime.combine(d, t), notes, **vals)
                    st.toast("Reading saved", icon="✅")
                    st.rerun()


def _trend(df, key: str, title: str, color: str, extra: str | None = None) -> go.Figure:
    meta = clinical.VITAL_META[key]
    sub = df.dropna(subset=[key])
    fig = go.Figure()
    if meta["low"] is not None:
        fig.add_hrect(y0=meta["low"], y1=meta["high"], fillcolor="#10B981", opacity=0.08, line_width=0,
                      annotation_text="normal range", annotation_position="top left",
                      annotation_font=dict(size=10, color="#059669"))
    fig.add_trace(go.Scatter(x=sub["recorded_at"], y=sub[key], name=meta["label"], mode="lines+markers",
                             line=dict(color=color, width=3, shape="spline"), marker=dict(size=6),
                             fill="tozeroy" if key == "weight" else None, fillcolor="rgba(13,148,136,0.06)"))
    if extra:
        s2 = df.dropna(subset=[extra])
        fig.add_trace(go.Scatter(x=s2["recorded_at"], y=s2[extra], name=clinical.VITAL_META[extra]["label"],
                                 mode="lines+markers", line=dict(color="#6366F1", width=3, shape="spline"), marker=dict(size=6)))
    fig.update_layout(title=f"{title} ({meta['unit']})")
    if key == "weight" and not sub.empty:
        fig.update_yaxes(range=[sub[key].min() - 2, sub[key].max() + 2])
    return ui.style_fig(fig, 300, legend=bool(extra))


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("Vitals tracker", "Track trends over time and share them with your doctor automatically.", "monitor_heart")

    latest = clinical.latest_vitals(user["id"])
    bp_label, bp_tone = clinical.bp_category(latest.get("systolic"), latest.get("diastolic"))
    cards = [{"label": "BP",
              "value": f"{int(latest['systolic'])}/{int(latest['diastolic'])}" if latest.get("systolic") and latest.get("diastolic") else "—",
              "icon": "cardiology", "tone": "rose", "sub": bp_label}]
    for key, tone, ic in (("heart_rate", "amber", "ecg_heart"), ("spo2", "sky", "pulmonology"),
                          ("glucose", "violet", "water_drop"), ("weight", "teal", "monitor_weight")):
        meta = clinical.VITAL_META[key]
        v = latest.get(key)
        short = {"heart_rate": "Heart rate", "spo2": "SpO₂", "glucose": "Glucose", "weight": "Weight"}[key]
        cards.append({"label": short, "value": f"{v:g}" if v is not None else "—", "icon": ic,
                      "tone": tone, "sub": f"{meta['unit']} · {clinical.vital_status(key, v)[0]}".replace(" range", "")})
    ui.stat_row(cards)
    st.write("")

    left, right = st.columns([1.6, 1], gap="large")
    with right:
        _log_form(user)
        with ui.card("vguide"):
            st.markdown("#### Reference ranges")
            st.caption("General adult guidance — your doctor may set personal targets.")
            for key in ("systolic", "diastolic", "heart_rate", "glucose", "spo2", "temperature"):
                m = clinical.VITAL_META[key]
                ui.html_block(ui.kv(m["label"], f"{m['low']}–{m['high']} {m['unit']}"))

    with left:
        period = st.segmented_control("Period", [7, 30, 90, 365], default=30, format_func=lambda d: f"{d} days",
                                      key="v_period")
        df = clinical.vitals_frame(user["id"], days=period or 30)
        if df.empty:
            with ui.card("vempty"):
                ui.empty("No readings in this period", "Log your first reading using the form.", "monitor_heart")
            return
        tabs = st.tabs(["Blood pressure", "Heart rate", "Glucose", "SpO₂", "Temperature", "Weight", "History"])
        specs = [("systolic", "Blood pressure", "#E11D48", "diastolic"), ("heart_rate", "Heart rate", "#F59E0B", None),
                 ("glucose", "Fasting glucose", "#8B5CF6", None), ("spo2", "Oxygen saturation", "#0EA5E9", None),
                 ("temperature", "Body temperature", "#EF4444", None), ("weight", "Weight", "#0D9488", None)]
        for tab, (key, title, color, extra) in zip(tabs[:-1], specs):
            with tab, ui.card(f"vt-{key}"):
                if df[key].notna().any():
                    ui.chart(_trend(df, key, title, color, extra), key=f"vchart_{key}")
                    s = df[key].dropna()
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Average", f"{s.mean():.1f}")
                    c2.metric("Lowest", f"{s.min():g}")
                    c3.metric("Highest", f"{s.max():g}")
                else:
                    ui.empty("No readings for this vital yet", "", "query_stats")
        with tabs[-1]:
            show = df.sort_values("recorded_at", ascending=False).copy()
            show["BP category"] = [clinical.bp_category(a, b)[0] for a, b in zip(show["systolic"], show["diastolic"])]
            st.dataframe(
                show[["recorded_at", "systolic", "diastolic", "BP category", "heart_rate", "glucose", "spo2",
                      "temperature", "weight", "notes"]],
                hide_index=True, width="stretch",
                column_config={
                    "recorded_at": st.column_config.DatetimeColumn("When", format="DD MMM YYYY, hh:mm a"),
                    "systolic": "Sys", "diastolic": "Dia", "heart_rate": "HR", "glucose": "Glucose",
                    "spo2": st.column_config.NumberColumn("SpO₂", format="%d%%"),
                    "temperature": st.column_config.NumberColumn("Temp", format="%.1f °C"),
                    "weight": st.column_config.NumberColumn("Weight", format="%.1f kg"),
                },
            )
            c1, c2 = st.columns([1, 1])
            c1.download_button("Export CSV", show.to_csv(index=False).encode(), "vitals.csv", "text/csv",
                               icon=":material/download:", width="stretch")
            with c2.popover("Delete a reading", icon=":material/delete:", width="stretch"):
                vid = st.selectbox("Reading", show["id"].tolist(),
                                   format_func=lambda i: nice_dt(str(show.loc[show["id"] == i, "recorded_at"].iloc[0])[:16]))
                if st.button("Delete", type="primary"):
                    clinical.delete_vital(user["id"], int(vid))
                    st.rerun()
