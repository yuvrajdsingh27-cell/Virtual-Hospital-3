"""Doctor discovery with filters, profiles, reviews and a guided booking checkout."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

import core_appointments as appts
import core_config as config
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import nice_date, nice_dt, today


@st.cache_data(ttl=60, show_spinner=False)
def _next_slot(doctor_id: int, _bust: int = 0):
    return appts.next_available(doctor_id, days=10)


def _slot_groups(slots):
    groups = {"🌅 Morning": [], "☀️ Afternoon": [], "🌙 Evening": []}
    for s in slots:
        key = "🌅 Morning" if s.hour < 12 else "☀️ Afternoon" if s.hour < 17 else "🌙 Evening"
        groups[key].append(s)
    return {k: v for k, v in groups.items() if v}


@st.dialog("Book a consultation", width="large")
def booking_dialog(doc: dict) -> None:
    user = nav.require_user("patient")
    if st.session_state.get("booked_appt"):
        if config.DEMO_MODE:
            st.success("🎉 Your appointment is confirmed! A receipt is available under **Billing**.")
        else:
            st.success("🎉 Your appointment is confirmed! Please pay the fee to the clinic; your bill is under **Billing**.")
        a = appts.get(st.session_state["booked_appt"])
        if a:
            ui.html_block(ui.person_row(a["doctor_name"], a["doctor_color"], a["specialty"],
                                        f'<div class="cs-pill-row">{ui.badge(nice_dt(a["scheduled_at"]), "teal", "schedule")}</div>'))
        c1, c2 = st.columns(2)
        if c1.button("View my appointments", type="primary", width="stretch"):
            st.session_state.pop("booked_appt", None)
            nav.go("appointments")
        if c2.button("Close", width="stretch"):
            st.session_state.pop("booked_appt", None)
            st.rerun()
        return

    ui.html_block(ui.person_row(doc["full_name"], doc["avatar_color"],
                                f"{doc['specialty']} · {doc['experience_years']} yrs · {doc['hospital'] or ''}",
                                f'<div class="cs-pill-row">{ui.badge(ui.stars(doc["rating"]), "amber")}'
                                f'{ui.badge(ui.money(doc["fee"]), "teal")}</div>', 52))
    st.write("")
    days = [today() + timedelta(days=i) for i in range(14)]
    nxt = _next_slot(doc["id"])
    first = nxt.date() if nxt and nxt.date() in days else days[0]
    day = st.pills("Choose a date", days, default=first, format_func=lambda d: d.strftime("%a %d %b"),
                   key=f"bk_day_{doc['id']}")
    if not day:
        st.info("Pick a date to see available times.")
        return
    slots = appts.available_slots(doc["id"], day)
    if not slots:
        ui.empty("No free slots on this day", "Try another date.", "event_busy")
        return
    counts = " · ".join(f"{k} {len(v)}" for k, v in _slot_groups(slots).items())
    chosen = st.pills(f"Available times ({counts})", slots, format_func=lambda t: t.strftime("%I:%M %p").lstrip("0"),
                      key=f"bk_slot_{doc['id']}_{day}")
    mode = st.segmented_control("Consultation type", list(config.CONSULT_MODES), default="video",
                                format_func=lambda m: {"video": "📹 Video", "audio": "📞 Audio", "chat": "💬 Chat"}[m],
                                key=f"bk_mode_{doc['id']}")
    reason = st.text_area("Reason for visit", placeholder="Briefly describe your symptoms or what you'd like to discuss",
                          key=f"bk_reason_{doc['id']}", max_chars=500)
    st.markdown("##### Payment")
    price = appts.price_breakdown(doc["fee"])
    pay_later = not config.DEMO_MODE  # live portal: the clinic collects the fee directly
    c1, c2 = st.columns([1.2, 1])
    with c1:
        if pay_later:
            method = "Pay to clinic"
            st.caption("💳 **Pay the fee directly to the clinic** (UPI, card or cash). The clinic will share the "
                       "payment details. Your receipt appears under Billing once they confirm payment.")
        else:
            method = st.radio("Pay with", ["UPI", "Card", "Net banking", "Wallet"], horizontal=True,
                              key=f"bk_pay_{doc['id']}")
            st.caption("🔒 Payments are simulated in this version. No money is charged.")
    with c2:
        ui.html_block(
            ui.kv("Consultation fee", ui.money(price["consult_fee"], 2))
            + ui.kv("Platform fee", ui.money(price["platform_fee"], 2))
            + ui.kv(f"GST ({int(config.GST_RATE * 100)}%)", ui.money(price["tax"], 2))
            + f'<div class="cs-kv" style="border:0;font-size:1.05rem;"><span><b>Total</b></span>'
              f'<span style="color:#0F766E">{ui.money(price["total"], 2)}</span></div>'
        )
    if chosen:
        st.info(f"You're booking **{nice_dt(chosen)}** with **{doc['full_name']}**.")
    label = "Confirm booking" if pay_later else f"Pay {ui.money(price['total'], 2)} & confirm"
    if st.button(label, type="primary", width="stretch", icon=":material/event_available:" if pay_later else ":material/lock:",
                 disabled=chosen is None or not mode, key=f"bk_go_{doc['id']}"):
        if not reason.strip():
            st.error("Please add a short reason for the visit — it helps your doctor prepare.")
            return
        with st.spinner("Booking your slot…" if pay_later else "Processing payment securely…"):
            ok, msg, appt_id = appts.book(user["id"], doc["id"], chosen, mode, reason, method, pay_later=pay_later)
        if ok:
            _next_slot.clear()
            st.session_state["booked_appt"] = appt_id
            st.rerun(scope="fragment")
        else:
            st.error(msg)


@st.dialog("Doctor profile", width="large")
def profile_dialog(doc: dict) -> None:
    rating_txt = f"{ui.stars(doc['rating'])} ({doc['reviews_count']})"
    pills = (ui.badge(rating_txt, "amber") + ui.badge(f"{doc['experience_years']} yrs exp", "indigo")
             + ui.badge("Verified", "green", "verified"))
    ui.html_block(ui.person_row(doc["full_name"], doc["avatar_color"], f"{doc['specialty']} · {doc['qualification']}",
                                f'<div class="cs-pill-row">{pills}</div>', 60))
    st.write("")
    st.markdown(doc.get("bio") or "_No bio yet._")
    c1, c2 = st.columns(2)
    with c1:
        ui.html_block(ui.kv("Clinic", doc.get("hospital")) + ui.kv("City", doc.get("city"))
                      + ui.kv("Languages", doc.get("languages")))
    with c2:
        ui.html_block(ui.kv("Consultation fee", ui.money(doc["fee"])) + ui.kv("Registration", doc.get("license_no"))
                      + ui.kv("Next available", nice_dt(_next_slot(doc["id"]))))
    st.markdown("##### Patient reviews")
    revs = users.doctor_reviews(doc["id"], 8)
    if not revs:
        st.caption("No reviews yet.")
    for r in revs:
        st.markdown(f"**{'★' * r['rating']}{'☆' * (5 - r['rating'])}** · {ui.esc((r['patient_name'] or 'Patient').split()[0])} · "
                    f"<span class='cs-note'>{nice_date(r['created_at'])}</span>", unsafe_allow_html=True)
        if r["comment"]:
            st.caption(r["comment"])


def render() -> None:
    nav.require_user("patient")
    ui.page_header("Find a doctor", "Verified specialists, transparent fees and instant booking.", "person_search")

    preset = st.session_state.pop("find_specialty", None)
    if preset:
        st.session_state["fd_spec"] = preset

    with ui.card("filters"):
        c1, c2, c3 = st.columns([2, 1.3, 1.1])
        search = c1.text_input("Search", placeholder="Name, specialty, hospital or city", key="fd_search",
                               label_visibility="collapsed")
        spec = c2.selectbox("Specialty", ["All specialties"] + config.SPECIALTIES, key="fd_spec",
                            label_visibility="collapsed")
        sort = c3.selectbox("Sort", ["Top rated", "Most experienced", "Fee: low to high", "Fee: high to low"],
                            key="fd_sort", label_visibility="collapsed")
        c4, c5, c6 = st.columns([1.3, 1.3, 1.1])
        max_fee = c4.slider(f"Max fee ({config.CURRENCY})", 200, 2000, 2000, 50, key="fd_fee")
        min_rating = c5.slider("Minimum rating", 0.0, 5.0, 0.0, 0.5, key="fd_rating")
        lang = c6.selectbox("Language", ["Any language"] + users.languages_offered(), key="fd_lang")

    st.markdown("**Browse by specialty**")
    chosen = st.pills("Specialties", config.SPECIALTIES, format_func=lambda s: f"{config.SPECIALTY_ICONS.get(s, '')} {s}",
                      key="fd_pills", label_visibility="collapsed")
    if chosen:
        spec = chosen

    docs = users.list_doctors(spec, search.strip(), max_fee, min_rating, lang, sort)
    st.caption(f"{len(docs)} doctor{'s' if len(docs) != 1 else ''} available")
    if not docs:
        ui.empty("No doctors match these filters", "Try widening the fee range or clearing the search.", "search_off")
        return

    for i in range(0, len(docs), 2):
        cols = st.columns(2, gap="medium")
        for col, doc in zip(cols, docs[i:i + 2]):
            with col, ui.card(f"doc-{doc['id']}"):
                nxt = _next_slot(doc["id"])
                pills = (ui.badge(f"{ui.stars(doc['rating'])} ({doc['reviews_count']})", "amber")
                         + ui.badge(f"{doc['experience_years']} yrs", "indigo")
                         + ui.badge(doc["city"] or "", "gray", "location_on")
                         + ui.badge("Verified", "green", "verified"))
                ui.html_block(
                    ui.person_row(
                        doc["full_name"], doc["avatar_color"],
                        f"{config.SPECIALTY_ICONS.get(doc['specialty'], '')} {doc['specialty']} · {doc['qualification']}",
                        f'<div class="cs-pill-row">{pills}</div>', 58)
                )
                ui.html_block(
                    f'<div style="display:flex;justify-content:space-between;margin:10px 0 4px 0;">'
                    f'<div class="cs-meta">🗣️ {ui.esc(doc["languages"])}</div>'
                    f'<div style="font-weight:800;color:#0F766E;font-size:1.1rem;">{ui.money(doc["fee"])}</div></div>'
                    f'<div class="cs-meta">⏱️ Next available: <b>{ui.esc(nice_dt(nxt) if nxt else "No slots in 10 days")}</b></div>'
                )
                b1, b2 = st.columns([1.3, 1])
                if b1.button("Book now", key=f"book_{doc['id']}", type="primary", width="stretch",
                             icon=":material/calendar_add_on:", disabled=nxt is None):
                    st.session_state.pop("booked_appt", None)
                    booking_dialog(doc)
                if b2.button("Profile", key=f"prof_{doc['id']}", width="stretch", icon=":material/badge:"):
                    profile_dialog(doc)
