"""Weekly availability editor with a live slot preview."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import core_appointments as appts
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import today

TIMES = [f"{h:02d}:{m:02d}" for h in range(6, 24) for m in (0, 30)]


def render() -> None:
    user = nav.require_user("doctor")
    ui.page_header("Schedule & availability", "Set your weekly consulting hours. Patients only see free slots.", "edit_calendar")
    df = users.availability_frame(user["id"])
    df["weekday"] = df["weekday"].map(lambda i: config.WEEKDAYS[int(i)])

    left, right = st.columns([1.3, 1], gap="large")
    with left, ui.card("avail"):
        st.markdown("#### Weekly hours")
        st.caption("Add a row per consulting block. Slot length decides how many patients fit in a block.")
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", key="avail_editor",
            column_config={
                "weekday": st.column_config.SelectboxColumn("Day", options=config.WEEKDAYS, required=True),
                "start_time": st.column_config.SelectboxColumn("From", options=TIMES, required=True),
                "end_time": st.column_config.SelectboxColumn("To", options=TIMES, required=True),
                "slot_minutes": st.column_config.SelectboxColumn("Slot (min)", options=[10, 15, 20, 30, 45, 60], required=True),
            },
        )
        c1, c2 = st.columns(2)
        if c1.button("Save schedule", type="primary", icon=":material/save:", width="stretch"):
            rows, errors = [], []
            for i, r in edited.dropna(subset=["weekday", "start_time", "end_time"]).iterrows():
                if r["start_time"] >= r["end_time"]:
                    errors.append(f"{r['weekday']} {r['start_time']}–{r['end_time']}: end must be after start")
                    continue
                rows.append((config.WEEKDAYS.index(r["weekday"]), r["start_time"], r["end_time"], int(r["slot_minutes"] or 30)))
            if errors:
                st.error("; ".join(errors))
            else:
                users.save_availability(user["id"], rows)
                st.toast("Schedule saved", icon="📅")
                st.rerun()
        if c2.button("Reset to Mon–Sat 10–1 & 5–8", width="stretch"):
            users.save_availability(user["id"], [(d, s, e, 30) for d in range(6) for s, e in (("10:00", "13:00"), ("17:00", "20:00"))])
            st.rerun()

    with right:
        with ui.card("heat"):
            st.markdown("#### Hours per day")
            if edited.empty:
                st.caption("No hours set.")
            else:
                tmp = edited.dropna(subset=["weekday", "start_time", "end_time"]).copy()
                tmp["hours"] = [(datetime.strptime(e, "%H:%M") - datetime.strptime(s, "%H:%M")).seconds / 3600
                                for s, e in zip(tmp["start_time"], tmp["end_time"])]
                agg = tmp.groupby("weekday", as_index=False)["hours"].sum()
                agg["weekday"] = pd.Categorical(agg["weekday"], config.WEEKDAYS, ordered=True)
                fig = px.bar(agg.sort_values("weekday"), x="weekday", y="hours", text_auto=".1f")
                fig.update_traces(marker_color="#0D9488", marker_line_width=0)
                ui.chart(ui.style_fig(fig, 240, legend=False), key="sched_hours")
        with ui.card("preview"):
            st.markdown("#### Free slots · next 7 days")
            rows = []
            for i in range(7):
                d = today() + timedelta(days=i)
                rows.append({"Date": d.strftime("%a %d %b"), "Free slots": len(appts.available_slots(user["id"], d))})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                         column_config={"Free slots": st.column_config.ProgressColumn("Free slots", min_value=0,
                                                                                       max_value=max(r["Free slots"] for r in rows) or 1,
                                                                                       format="%d")})
