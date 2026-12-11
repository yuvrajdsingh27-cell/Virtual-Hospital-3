"""Scheduling, booking, payments, cancellations and reviews."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import pandas as pd

import core_config as config
import core_db as db
from core_comms import audit, notify
from core_security import new_token
from core_timeutil import nice_dt, now, parse, stamp, to_db

ACTIVE = ("pending", "confirmed")

APPT_SELECT = """
SELECT a.*,
       p.full_name AS patient_name, p.avatar_color AS patient_color, p.dob AS patient_dob,
       p.gender AS patient_gender,
       d.full_name AS doctor_name, d.avatar_color AS doctor_color,
       dp.specialty, dp.qualification
FROM appointments a
JOIN users p ON p.id = a.patient_id
JOIN users d ON d.id = a.doctor_id
JOIN doctor_profiles dp ON dp.user_id = a.doctor_id
"""


# ── Slots ───────────────────────────────────────────────────────────────────
def available_slots(doctor_id: int, day: date) -> list[datetime]:
    blocks = db.query(
        "SELECT start_time, end_time, slot_minutes FROM availability WHERE doctor_id=? AND weekday=? ORDER BY start_time",
        (doctor_id, day.weekday()),
    )
    booked = {
        r["scheduled_at"]
        for r in db.query(
            "SELECT scheduled_at FROM appointments WHERE doctor_id=? AND scheduled_at LIKE ? AND status IN ('pending','confirmed')",
            (doctor_id, f"{day.isoformat()}%"),
        )
    }
    cutoff = now() + timedelta(minutes=15)
    slots: list[datetime] = []
    for b in blocks:
        start = datetime.combine(day, datetime.strptime(b["start_time"], "%H:%M").time())
        end = datetime.combine(day, datetime.strptime(b["end_time"], "%H:%M").time())
        step = timedelta(minutes=int(b["slot_minutes"] or 30))
        t = start
        while t + step <= end:
            if t > cutoff and to_db(t) not in booked:
                slots.append(t)
            t += step
    return sorted(set(slots))


def next_available(doctor_id: int, days: int = 14) -> datetime | None:
    d = now().date()
    for i in range(days):
        s = available_slots(doctor_id, d + timedelta(days=i))
        if s:
            return s[0]
    return None


def price_breakdown(fee: float) -> dict:
    tax = round(config.PLATFORM_FEE * config.GST_RATE, 2)
    return {
        "consult_fee": round(fee, 2),
        "platform_fee": config.PLATFORM_FEE,
        "tax": tax,
        "total": round(fee + config.PLATFORM_FEE + tax, 2),
    }


def _room_id() -> str:
    brand = re.sub(r"[^A-Za-z0-9]", "", config.APP_NAME) or "Telehealth"
    return f"{brand}-{re.sub(r'[^A-Za-z0-9]', '', new_token(16))}"


# ── Booking ─────────────────────────────────────────────────────────────────
def book(
    patient_id: int,
    doctor_id: int,
    when: datetime,
    mode: str,
    reason: str,
    payment_method: str,
    pay_later: bool = False,
) -> tuple[bool, str, int | None]:
    """pay_later=True: no online payment; the bill stays 'pending' until the clinic marks it paid."""
    doc = db.query_one(
        """SELECT u.full_name, d.fee, d.is_verified FROM users u JOIN doctor_profiles d ON d.user_id=u.id
           WHERE u.id=? AND u.is_active=1""",
        (doctor_id,),
    )
    if not doc or not doc["is_verified"]:
        return False, "This doctor is not available for booking.", None
    if when <= now():
        return False, "Please choose a time in the future.", None
    clash = db.query_one(
        "SELECT id FROM appointments WHERE patient_id=? AND scheduled_at=? AND status IN ('pending','confirmed')",
        (patient_id, to_db(when)),
    )
    if clash:
        return False, "You already have another appointment at this time.", None

    price = price_breakdown(doc["fee"])
    ts = stamp()
    try:
        with db.get_conn() as conn:
            cur = conn.execute(
                """INSERT INTO appointments (patient_id, doctor_id, scheduled_at, duration, mode, reason, status,
                                             room_id, fee, payment_status, created_at)
                   VALUES (?,?,?,?,?,?,'confirmed',?,?,?,?)""",
                (patient_id, doctor_id, to_db(when), 30, mode, reason.strip(), _room_id(), doc["fee"],
                 "pending" if pay_later else "paid", ts),
            )
            appt_id = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO invoices (invoice_no, appointment_id, patient_id, doctor_id, consult_fee,
                                         platform_fee, tax, total, method, status, txn_ref, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f"INV-{now():%Y%m}-{appt_id:05d}", appt_id, patient_id, doctor_id, price["consult_fee"],
                 price["platform_fee"], price["tax"], price["total"], payment_method,
                 "pending" if pay_later else "paid", None if pay_later else f"TXN{new_token(6).upper()}", ts),
            )
    except db.IntegrityError:
        return False, "Sorry — that slot was just taken. Please pick another time.", None

    patient = db.query_one("SELECT full_name FROM users WHERE id=?", (patient_id,))
    notify(patient_id, "Appointment confirmed", f"{doc['full_name']} · {nice_dt(when)}", "success")
    notify(doctor_id, "New appointment booked", f"{patient['full_name']} · {nice_dt(when)}", "info")
    audit(patient_id, "appointment_booked", f"#{appt_id} with doctor #{doctor_id} at {to_db(when)}")
    return True, ("Appointment confirmed. Please pay the clinic." if pay_later
                  else "Appointment confirmed and payment received."), appt_id


def get(appt_id: int) -> dict | None:
    return db.query_one(APPT_SELECT + " WHERE a.id=?", (appt_id,))


def for_patient(patient_id: int, scope: str = "all") -> list[dict]:
    return _list("a.patient_id=?", patient_id, scope)


def for_doctor(doctor_id: int, scope: str = "all") -> list[dict]:
    return _list("a.doctor_id=?", doctor_id, scope)


def _list(where: str, uid: int, scope: str) -> list[dict]:
    sql = APPT_SELECT + f" WHERE {where}"
    params: list = [uid]
    order = "a.scheduled_at DESC"
    if scope == "upcoming":
        sql += " AND a.status IN ('pending','confirmed') AND a.scheduled_at >= ?"
        params.append(to_db(now() - timedelta(minutes=60)))
        order = "a.scheduled_at ASC"
    elif scope == "past":
        sql += " AND (a.status IN ('completed','cancelled','no_show') OR a.scheduled_at < ?)"
        params.append(to_db(now() - timedelta(minutes=60)))
    elif scope == "today":
        sql += " AND a.scheduled_at LIKE ?"
        params.append(f"{now().date().isoformat()}%")
        order = "a.scheduled_at ASC"
    return db.query(sql + f" ORDER BY {order}", params)


def can_join(appt: dict) -> tuple[bool, str]:
    """Video room opens 15 minutes before the slot and closes 60 minutes after it."""
    if appt["status"] != "confirmed":
        return False, "Only confirmed appointments can be joined."
    start = parse(appt["scheduled_at"])
    if start is None:
        return False, "Invalid appointment time."
    if now() < start - timedelta(minutes=15):
        return False, "Room opens 15 minutes before the start time."
    if now() > start + timedelta(minutes=60):
        return False, "This session window has ended."
    return True, "Room is open."


def cancel(appt_id: int, by_user: dict, reason: str = "") -> tuple[bool, str]:
    appt = get(appt_id)
    if not appt or appt["status"] not in ACTIVE:
        return False, "This appointment can no longer be cancelled."
    if by_user["id"] not in (appt["patient_id"], appt["doctor_id"]) and by_user["role"] != "admin":
        return False, "Not allowed."
    start = parse(appt["scheduled_at"])
    unpaid = appt.get("payment_status") == "pending"  # nothing was charged yet
    full_refund = not unpaid and (by_user["role"] != "patient"
                                  or (start - now()) >= timedelta(hours=config.REFUND_WINDOW_HOURS))
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE appointments SET status='cancelled', cancel_reason=?, cancelled_by=?, payment_status=? WHERE id=?",
            (reason.strip(), by_user["role"], "not_charged" if unpaid else ("refunded" if full_refund else "paid"),
             appt_id),
        )
        if unpaid:  # withdraw the unpaid bill
            conn.execute("DELETE FROM invoices WHERE appointment_id=? AND status='pending'", (appt_id,))
        elif full_refund:
            conn.execute("UPDATE invoices SET status='refunded' WHERE appointment_id=?", (appt_id,))
    other = appt["doctor_id"] if by_user["id"] == appt["patient_id"] else appt["patient_id"]
    refund_txt = " A full refund has been initiated." if full_refund else ""
    notify(other, "Appointment cancelled", f"{nice_dt(appt['scheduled_at'])} was cancelled by the {by_user['role']}.{refund_txt}", "warning")
    if by_user["id"] != appt["patient_id"] and full_refund:
        notify(appt["patient_id"], "Refund initiated", "Your payment will be returned in 3–5 working days.", "info")
    audit(by_user["id"], "appointment_cancelled", f"#{appt_id} {reason}")
    if unpaid:
        return True, "Appointment cancelled. Nothing was charged."
    if full_refund:
        return True, "Appointment cancelled. Full refund initiated."
    return True, f"Appointment cancelled. Cancellations within {config.REFUND_WINDOW_HOURS} h of the slot are not refundable."


def reschedule(appt_id: int, by_user: dict, new_when: datetime) -> tuple[bool, str]:
    appt = get(appt_id)
    if not appt or appt["status"] not in ACTIVE:
        return False, "This appointment can't be rescheduled."
    if by_user["id"] not in (appt["patient_id"], appt["doctor_id"]) and by_user["role"] != "admin":
        return False, "Not allowed."
    if new_when <= now():
        return False, "Please choose a future time."
    try:
        db.execute("UPDATE appointments SET scheduled_at=? WHERE id=?", (to_db(new_when), appt_id))
    except db.IntegrityError:
        return False, "That slot was just taken. Please choose another."
    other = appt["doctor_id"] if by_user["id"] == appt["patient_id"] else appt["patient_id"]
    notify(other, "Appointment rescheduled", f"Moved to {nice_dt(new_when)}", "info")
    audit(by_user["id"], "appointment_rescheduled", f"#{appt_id} -> {to_db(new_when)}")
    return True, f"Rescheduled to {nice_dt(new_when)}."


def mark_paid(admin_id: int, appt_id: int, method: str) -> bool:
    """Clinic received the fee (UPI, cash, card…) for a pay-at-clinic booking."""
    who = db.query_one("SELECT role, is_active FROM users WHERE id=?", (admin_id,))
    if not who or who["role"] != "admin" or not who["is_active"]:
        raise PermissionError("Administrator access required.")
    appt = get(appt_id)
    if not appt or appt.get("payment_status") != "pending":
        return False
    with db.get_conn() as conn:
        conn.execute("UPDATE invoices SET status='paid', method=?, txn_ref=? WHERE appointment_id=? AND status='pending'",
                     (method, f"RCPT{new_token(6).upper()}", appt_id))
        conn.execute("UPDATE appointments SET payment_status='paid' WHERE id=?", (appt_id,))
    notify(appt["patient_id"], "Payment received", f"Thank you. Your receipt for {nice_dt(appt['scheduled_at'])} "
           "is under Billing.", "success")
    audit(admin_id, "payment_marked_paid", f"#{appt_id} via {method}")
    return True


def mark_no_show(appt_id: int, doctor_id: int) -> None:
    db.execute("UPDATE appointments SET status='no_show' WHERE id=? AND doctor_id=?", (appt_id, doctor_id))
    audit(doctor_id, "appointment_no_show", f"#{appt_id}")


# ── Reviews ─────────────────────────────────────────────────────────────────
def add_review(appt_id: int, patient_id: int, rating: int, comment: str) -> tuple[bool, str]:
    appt = get(appt_id)
    if not appt or appt["patient_id"] != patient_id or appt["status"] != "completed":
        return False, "You can only review completed consultations."
    try:
        db.execute(
            "INSERT INTO reviews (appointment_id, patient_id, doctor_id, rating, comment, created_at) VALUES (?,?,?,?,?,?)",
            (appt_id, patient_id, appt["doctor_id"], int(rating), comment.strip(), stamp()),
        )
    except db.IntegrityError:
        return False, "You've already reviewed this consultation."
    refresh_rating(appt["doctor_id"])
    notify(appt["doctor_id"], f"New {rating}★ review", comment[:120] or "A patient rated your consultation.", "info")
    return True, "Thanks for your feedback!"


def refresh_rating(doctor_id: int) -> None:
    row = db.query_one("SELECT AVG(rating) AS r, COUNT(*) AS n FROM reviews WHERE doctor_id=?", (doctor_id,))
    db.execute(
        "UPDATE doctor_profiles SET rating=?, reviews_count=? WHERE user_id=?",
        (round(row["r"] or 0, 2), row["n"] or 0, doctor_id),
    )


def reviewed_ids(patient_id: int) -> set[int]:
    return {r["appointment_id"] for r in db.query("SELECT appointment_id FROM reviews WHERE patient_id=?", (patient_id,))}


# ── Billing ─────────────────────────────────────────────────────────────────
def invoices_for_patient(patient_id: int) -> pd.DataFrame:
    return db.frame(
        """SELECT i.*, u.full_name AS doctor_name, dp.specialty, a.scheduled_at
           FROM invoices i
           LEFT JOIN users u ON u.id=i.doctor_id
           LEFT JOIN doctor_profiles dp ON dp.user_id=i.doctor_id
           LEFT JOIN appointments a ON a.id=i.appointment_id
           WHERE i.patient_id=? ORDER BY i.created_at DESC""",
        (patient_id,),
    )


def invoice(invoice_id: int) -> dict | None:
    return db.query_one(
        """SELECT i.*, d.full_name AS doctor_name, dp.specialty, a.scheduled_at, a.mode,
                  p.full_name AS patient_name, p.email AS patient_email, p.phone AS patient_phone
           FROM invoices i
           JOIN users p ON p.id=i.patient_id
           LEFT JOIN users d ON d.id=i.doctor_id
           LEFT JOIN doctor_profiles dp ON dp.user_id=i.doctor_id
           LEFT JOIN appointments a ON a.id=i.appointment_id
           WHERE i.id=?""",
        (invoice_id,),
    )


def all_appointments_frame() -> pd.DataFrame:
    return db.frame(
        """SELECT a.id, a.scheduled_at, a.status, a.mode, a.fee, a.payment_status, a.reason,
                  p.full_name AS patient, d.full_name AS doctor, dp.specialty, p.city
           FROM appointments a
           JOIN users p ON p.id=a.patient_id
           JOIN users d ON d.id=a.doctor_id
           JOIN doctor_profiles dp ON dp.user_id=a.doctor_id
           ORDER BY a.scheduled_at DESC"""
    )
