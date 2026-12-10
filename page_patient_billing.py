"""Invoices, payment history and spending insights."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

import core_appointments as appts
import core_nav as nav
import core_pdf as pdf
import core_ui as ui


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("Billing & payments", "Transparent pricing with GST invoices for every consultation.", "receipt_long")
    df = appts.invoices_for_patient(user["id"])
    if df.empty:
        with ui.card("bempty"):
            ui.empty("No payments yet", "Invoices appear here when you book a consultation.", "receipt_long")
        return

    paid = df[df["status"] == "paid"]
    refunded = df[df["status"] == "refunded"]
    ui.stat_row([
        {"label": "Total spent", "value": ui.money(paid["total"].sum()), "icon": "payments", "tone": "teal",
         "sub": f"{len(paid)} paid invoice(s)"},
        {"label": "Refunded", "value": ui.money(refunded["total"].sum()), "icon": "currency_exchange", "tone": "orange",
         "sub": f"{len(refunded)} refund(s)"},
        {"label": "Avg. consult fee", "value": ui.money(paid["consult_fee"].mean() if len(paid) else 0),
         "icon": "stethoscope", "tone": "indigo", "sub": "Before taxes"},
    ])
    st.write("")

    c1, c2 = st.columns([2, 1], gap="large")
    with c1, ui.card("inv"):
        st.markdown("#### Invoices")
        show = df[["id", "invoice_no", "created_at", "doctor_name", "total", "method", "status"]].copy()
        st.dataframe(
            show.drop(columns=["id"]), hide_index=True, width="stretch",
            column_config={
                "invoice_no": "Invoice", "created_at": st.column_config.DatetimeColumn("Date", format="DD MMM YYYY"),
                "doctor_name": "Doctor",
                "total": st.column_config.NumberColumn("Amount", format="₹%.2f"),
                "method": "Payment method", "status": "Status",
            },
        )
        inv_id = st.selectbox("Download an invoice", show["id"].tolist(),
                              format_func=lambda i: f"{show.loc[show['id'] == i, 'invoice_no'].iloc[0]} · "
                                                    f"{show.loc[show['id'] == i, 'doctor_name'].iloc[0]}")
        inv = appts.invoice(int(inv_id))
        if inv:
            st.download_button("Download invoice PDF", pdf.invoice_pdf(inv), f"{inv['invoice_no']}.pdf", "application/pdf",
                               icon=":material/download:", type="primary")
    with c2, ui.card("spend"):
        st.markdown("#### Spending by specialty")
        by = paid.groupby("specialty", as_index=False)["total"].sum()
        if by.empty:
            st.caption("Nothing yet.")
        else:
            fig = px.pie(by, names="specialty", values="total", hole=0.62)
            fig.update_traces(textinfo="percent", textposition="inside")
            ui.chart(ui.style_fig(fig, 300), key="spend_pie")
