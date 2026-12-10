"""Clinical data: vitals, medical records, consultation notes and e-prescriptions."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

import core_db as db
from core_comms import audit, notify
from core_timeutil import now, stamp, to_db

# ── Vitals reference ranges (adult, general guidance) ───────────────────────
VITAL_META = {
    "systolic": {"label": "Systolic BP", "unit": "mmHg", "low": 90, "high": 120, "icon": "🫀"},
    "diastolic": {"label": "Diastolic BP", "unit": "mmHg", "low": 60, "high": 80, "icon": "🫀"},
    "heart_rate": {"label": "Heart rate", "unit": "bpm", "low": 60, "high": 100, "icon": "💓"},
    "glucose": {"label": "Blood glucose (fasting)", "unit": "mg/dL", "low": 70, "high": 99, "icon": "🩸"},
    "spo2": {"label": "SpO₂", "unit": "%", "low": 95, "high": 100, "icon": "🫁"},
    "temperature": {"label": "Temperature", "unit": "°C", "low": 36.1, "high": 37.2, "icon": "🌡️"},
    "weight": {"label": "Weight", "unit": "kg", "low": None, "high": None, "icon": "⚖️"},
}


def bp_category(sys_: float | None, dia: float | None) -> tuple[str, str]:
    """AHA blood pressure categories → (label, tone)."""
    if sys_ is None or dia is None or pd.isna(sys_) or pd.isna(dia):
        return "No reading", "gray"
    if sys_ > 180 or dia > 120:
        return "Hypertensive crisis", "red"
    if sys_ >= 140 or dia >= 90:
        return "High · Stage 2", "red"
    if sys_ >= 130 or dia >= 80:
        return "High · Stage 1", "orange"
    if sys_ >= 120:
        return "Elevated", "yellow"
    if sys_ < 90 or dia < 60:
        return "Low", "blue"
    return "Normal", "green"


def vital_status(key: str, value) -> tuple[str, str]:
    meta = VITAL_META.get(key)
    if value is None or meta is None or pd.isna(value):
        return "—", "gray"
    if meta["low"] is None:
        return "Tracked", "blue"
    if value < meta["low"]:
        return "Low", "blue"
    if value > meta["high"]:
        if key == "glucose":
            return ("Diabetic range" if value >= 126 else "Pre-diabetic range"), ("red" if value >= 126 else "orange")
        if key == "temperature":
            return ("Fever" if value >= 38 else "Slightly high"), ("red" if value >= 38 else "orange")
        return "High", "orange"
    return "Normal", "green"


def add_vitals(patient_id: int, recorded_at, notes: str = "", **values) -> None:
    cols = ["systolic", "diastolic", "heart_rate", "glucose", "spo2", "temperature", "weight"]
    vals = [values.get(c) for c in cols]
    db.execute(
        f"INSERT INTO vitals (patient_id, recorded_at, {', '.join(cols)}, notes) VALUES (?,?,{','.join('?'*len(cols))},?)",
        (patient_id, to_db(recorded_at), *vals, notes.strip()),
    )
    s, d = values.get("systolic"), values.get("diastolic")
    label, tone = bp_category(s, d)
    if tone == "red":
        notify(patient_id, f"Blood pressure alert: {label}", f"Reading {s}/{d} mmHg. Consider consulting a doctor.", "error")
    spo2 = values.get("spo2")
    if spo2 is not None and spo2 < 92:
        notify(patient_id, "Low oxygen saturation", f"SpO₂ {spo2}% — seek medical advice promptly.", "error")
    audit(patient_id, "vitals_logged")


def vitals_frame(patient_id: int, days: int | None = None) -> pd.DataFrame:
    sql = "SELECT * FROM vitals WHERE patient_id=?"
    params: list = [patient_id]
    if days:
        sql += " AND recorded_at >= ?"
        params.append(to_db(now() - timedelta(days=days)))
    df = db.frame(sql + " ORDER BY recorded_at", params)
    if not df.empty:
        df["recorded_at"] = pd.to_datetime(df["recorded_at"])
    return df


def latest_vitals(patient_id: int) -> dict:
    """Most recent non-null value of each vital."""
    out = {}
    for key in VITAL_META:
        row = db.query_one(
            f"SELECT {key} AS v, recorded_at FROM vitals WHERE patient_id=? AND {key} IS NOT NULL ORDER BY recorded_at DESC LIMIT 1",
            (patient_id,),
        )
        out[key] = row["v"] if row else None
        out[f"{key}_at"] = row["recorded_at"] if row else None
    return out


def delete_vital(patient_id: int, vital_id: int) -> None:
    db.execute("DELETE FROM vitals WHERE id=? AND patient_id=?", (vital_id, patient_id))


# ── Records ─────────────────────────────────────────────────────────────────
def add_record(patient_id: int, title: str, category: str, filename: str, mime: str, data: bytes, notes: str = "") -> None:
    db.execute(
        """INSERT INTO records (patient_id, title, category, filename, mime, size_bytes, data, notes, uploaded_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (patient_id, title.strip() or filename, category, filename, mime, len(data), data, notes.strip(), stamp()),
    )
    audit(patient_id, "record_uploaded", filename)


def records(patient_id: int) -> list[dict]:
    return db.query(
        "SELECT id, title, category, filename, mime, size_bytes, notes, uploaded_at FROM records WHERE patient_id=? ORDER BY uploaded_at DESC",
        (patient_id,),
    )


def record_blob(record_id: int, patient_id: int) -> dict | None:
    return db.query_one("SELECT * FROM records WHERE id=? AND patient_id=?", (record_id, patient_id))


def delete_record(record_id: int, patient_id: int) -> None:
    db.execute("DELETE FROM records WHERE id=? AND patient_id=?", (record_id, patient_id))
    audit(patient_id, "record_deleted", f"#{record_id}")


# ── Consultations & prescriptions ───────────────────────────────────────────
def complete_consultation(
    appt: dict,
    soap: dict,
    diagnosis: str,
    medicines: list[dict],
    advice: str,
    follow_up: str | None,
) -> int | None:
    ts = stamp()
    rx_id = None
    with db.get_conn() as conn:
        conn.execute(
            """INSERT INTO consultations (appointment_id, subjective, objective, assessment, plan, diagnosis,
                                          follow_up_date, created_at)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(appointment_id) DO UPDATE SET subjective=excluded.subjective,
                 objective=excluded.objective, assessment=excluded.assessment, plan=excluded.plan,
                 diagnosis=excluded.diagnosis, follow_up_date=excluded.follow_up_date""",
            (appt["id"], soap.get("subjective"), soap.get("objective"), soap.get("assessment"),
             soap.get("plan"), diagnosis, follow_up, ts),
        )
        meds = [m for m in medicines if str(m.get("medicine") or "").strip()]
        if meds or advice.strip():
            cur = conn.execute(
                "INSERT INTO prescriptions (appointment_id, patient_id, doctor_id, diagnosis, advice, created_at) VALUES (?,?,?,?,?,?)",
                (appt["id"], appt["patient_id"], appt["doctor_id"], diagnosis, advice.strip(), ts),
            )
            rx_id = int(cur.lastrowid)
            conn.executemany(
                """INSERT INTO prescription_items (prescription_id, medicine, dosage, frequency, duration, instructions)
                   VALUES (?,?,?,?,?,?)""",
                [(rx_id, str(m.get("medicine")).strip(), m.get("dosage") or "", m.get("frequency") or "",
                  m.get("duration") or "", m.get("instructions") or "") for m in meds],
            )
        conn.execute("UPDATE appointments SET status='completed' WHERE id=?", (appt["id"],))
    body = f"Diagnosis: {diagnosis or '—'}."
    if rx_id:
        body += " Your e-prescription is ready to download."
    if follow_up:
        body += f" Follow-up advised on {follow_up}."
    notify(appt["patient_id"], f"Consultation summary from {appt['doctor_name']}", body, "success")
    audit(appt["doctor_id"], "consultation_completed", f"appointment #{appt['id']}")
    return rx_id


def consultation_for(appt_id: int) -> dict | None:
    return db.query_one("SELECT * FROM consultations WHERE appointment_id=?", (appt_id,))


def history(patient_id: int, limit: int = 20) -> list[dict]:
    return db.query(
        """SELECT c.*, a.scheduled_at, a.reason, d.full_name AS doctor_name, dp.specialty
           FROM consultations c
           JOIN appointments a ON a.id=c.appointment_id
           JOIN users d ON d.id=a.doctor_id
           JOIN doctor_profiles dp ON dp.user_id=a.doctor_id
           WHERE a.patient_id=? ORDER BY a.scheduled_at DESC LIMIT ?""",
        (patient_id, limit),
    )


def prescriptions_for_patient(patient_id: int) -> list[dict]:
    rows = db.query(
        """SELECT r.*, d.full_name AS doctor_name, dp.specialty, dp.qualification, dp.license_no, dp.hospital,
                  a.scheduled_at
           FROM prescriptions r
           JOIN users d ON d.id=r.doctor_id
           JOIN doctor_profiles dp ON dp.user_id=r.doctor_id
           LEFT JOIN appointments a ON a.id=r.appointment_id
           WHERE r.patient_id=? ORDER BY r.created_at DESC""",
        (patient_id,),
    )
    for r in rows:
        r["items"] = prescription_items(r["id"])
    return rows


def prescriptions_by_doctor(doctor_id: int) -> int:
    return db.scalar("SELECT COUNT(*) FROM prescriptions WHERE doctor_id=?", (doctor_id,))


def prescription_items(rx_id: int) -> list[dict]:
    return db.query(
        "SELECT medicine, dosage, frequency, duration, instructions FROM prescription_items WHERE prescription_id=? ORDER BY id",
        (rx_id,),
    )


def active_medications(patient_id: int, days: int = 30) -> list[dict]:
    since = to_db(now() - timedelta(days=days))
    return db.query(
        """SELECT i.*, r.created_at, d.full_name AS doctor_name FROM prescription_items i
           JOIN prescriptions r ON r.id=i.prescription_id
           JOIN users d ON d.id=r.doctor_id
           WHERE r.patient_id=? AND r.created_at>=? ORDER BY r.created_at DESC""",
        (patient_id, since),
    )
