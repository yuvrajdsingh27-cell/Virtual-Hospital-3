"""Platform analytics for administrators."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

import core_analytics as analytics
import core_config as config
import core_nav as nav
import core_ui as ui


def render() -> None:
    nav.require_user("admin")
    if not config.DEMO_MODE:
        import core_crypto as crypto
        import core_db as db

        if not db.is_permanent() or not crypto.enabled() or not crypto.key_matches_database():
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            c1.warning("**Data safety needs attention.** Patient data isn't fully protected yet.",
                       icon=":material/shield_lock:")
            if c2.button("Fix it", type="primary", width="stretch"):
                nav.go("data_safety")
    k = analytics.platform_kpis()
    ui.hero("Platform command centre",
            "Live view of growth, utilisation, revenue and quality across the network.",
            eyebrow=f"{config.APP_NAME} · Admin",
            chips=[f"🩺 {k['doctors']} verified doctors", f"⏳ {k['pending_doctors']} awaiting verification",
                   f"⭐ {k['avg_rating']:.2f} average rating" if k["avg_rating"] else "⭐ No ratings yet"])

    total = max(k["completed"] + k["cancelled"], 1)
    ui.stat_row([
        {"label": "Patients", "value": f"{k['patients']:,}", "icon": "group", "tone": "teal",
         "sub": f"+{k['new_patients_30d']} in 30 days"},
        {"label": "Consultations", "value": f"{k['completed']:,}", "icon": "stethoscope", "tone": "indigo",
         "sub": f"{k['upcoming']} upcoming"},
        {"label": "Gross bookings", "value": ui.money(k["gmv"]), "icon": "payments", "tone": "green",
         "sub": f"{ui.money(k['gmv_month'])} this month"},
        {"label": "Platform fees", "value": ui.money(k["platform_revenue"]), "icon": "account_balance", "tone": "amber",
         "sub": f"Cancellation rate {k['cancelled'] / total:.0%}"},
    ])
    st.write("")

    c1, c2 = st.columns([1.6, 1], gap="large")
    with c1, ui.card("a_trend"):
        st.markdown("#### Appointments · last 60 days")
        df = analytics.appointments_daily(60)
        if df.empty:
            ui.empty("No appointments yet", "Bookings will chart here as patients start booking.", "bar_chart")
        else:
            df["status"] = df["status"].str.replace("_", " ").str.title()
            fig = px.bar(df, x="day", y="n", color="status",
                         color_discrete_map={"Completed": "#0D9488", "Confirmed": "#6366F1", "Cancelled": "#F43F5E",
                                             "No Show": "#94A3B8"})
            fig.update_traces(marker_line_width=0)
            ui.chart(ui.style_fig(fig, 320), key="a_trend_chart")
    with c2, ui.card("a_mode"):
        st.markdown("#### Consultation channels")
        m = analytics.mode_split()
        if m.empty:
            ui.empty("No consultations yet", "", "donut_large")
        else:
            m["mode"] = m["mode"].map(config.CONSULT_MODES).fillna(m["mode"])
            fig = px.pie(m, names="mode", values="n", hole=0.62)
            fig.update_traces(textinfo="percent", textposition="inside", insidetextfont=dict(color="#fff"))
            ui.chart(ui.style_fig(fig, 320), key="a_mode_chart")

    c3, c4 = st.columns(2, gap="large")
    with c3, ui.card("a_spec"):
        st.markdown("#### Revenue by specialty")
        r = analytics.revenue_by_specialty()
        if r.empty:
            ui.empty("No revenue yet", "", "payments")
        else:
            fig = px.bar(r.sort_values("revenue"), x="revenue", y="specialty", orientation="h", text_auto=".2s")
            fig.update_traces(marker_color="#6366F1", marker_line_width=0)
            ui.chart(ui.style_fig(fig, 380, legend=False), key="a_spec_chart")
    with c4, ui.card("a_month"):
        st.markdown("#### Monthly revenue")
        mr = analytics.revenue_monthly()
        if mr.empty:
            ui.empty("No revenue yet", "", "show_chart")
        else:
            long = mr.melt(id_vars="month", value_vars=["consult", "platform"], var_name="stream", value_name="amount")
            long["stream"] = long["stream"].map({"consult": "Doctor payouts", "platform": "Platform + GST"})
            fig = px.area(long, x="month", y="amount", color="stream", line_shape="spline")
            ui.chart(ui.style_fig(fig, 380), key="a_month_chart")

    c5, c6 = st.columns([1.6, 1], gap="large")
    with c5, ui.card("a_top"):
        st.markdown("#### Top doctors")
        top = analytics.top_doctors(10)
        if top.empty:
            ui.empty("No verified doctors yet", "Approve doctors under Doctor verification.", "stethoscope")
        else:
            st.dataframe(top, hide_index=True, width="stretch", column_config={
                "doctor": "Doctor", "specialty": "Specialty",
                "rating": st.column_config.NumberColumn("Rating", format="%.2f ★"),
                "reviews_count": "Reviews", "consultations": st.column_config.ProgressColumn(
                    "Consultations", min_value=0, max_value=max(int(top["consultations"].fillna(0).max()), 1),
                    format="%d"),
                "earnings": st.column_config.NumberColumn("Earnings", format="₹%d"),
            })
    with c6, ui.card("a_city"):
        st.markdown("#### Patients by city")
        cities = analytics.patients_by_city().head(10)
        if cities.empty:
            ui.empty("No patients yet", "", "location_city")
        else:
            fig = px.bar(cities.sort_values("patients"), x="patients", y="city", orientation="h")
            fig.update_traces(marker_color="#0D9488", marker_line_width=0)
            ui.chart(ui.style_fig(fig, 360, legend=False), key="a_city_chart")
