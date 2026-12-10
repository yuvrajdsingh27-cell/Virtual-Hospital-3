"""Aggregations for the doctor and admin dashboards."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

import core_db as db
from core_timeutil import now, to_db


def platform_kpis() -> dict:
    month_start = now().replace(day=1, hour=0, minute=0, second=0).strftime("%Y-%m-%d")
    return {
        "patients": db.scalar("SELECT COUNT(*) FROM users WHERE role='patient' AND is_active=1"),
        "doctors": db.scalar(
            "SELECT COUNT(*) FROM users u JOIN doctor_profiles d ON d.user_id=u.id WHERE u.is_active=1 AND d.is_verified=1"
        ),
        "pending_doctors": db.scalar(
            "SELECT COUNT(*) FROM users u JOIN doctor_profiles d ON d.user_id=u.id WHERE u.is_active=1 AND d.is_verified=0"
        ),
        "appointments": db.scalar("SELECT COUNT(*) FROM appointments"),
        "upcoming": db.scalar(
            "SELECT COUNT(*) FROM appointments WHERE status='confirmed' AND scheduled_at>=?", (to_db(now()),)
        ),
        "completed": db.scalar("SELECT COUNT(*) FROM appointments WHERE status='completed'"),
        "cancelled": db.scalar("SELECT COUNT(*) FROM appointments WHERE status='cancelled'"),
        "gmv": db.scalar("SELECT SUM(total) FROM invoices WHERE status='paid'"),
        "platform_revenue": db.scalar("SELECT SUM(platform_fee) FROM invoices WHERE status='paid'"),
        "gmv_month": db.scalar("SELECT SUM(total) FROM invoices WHERE status='paid' AND created_at>=?", (month_start,)),
        "avg_rating": db.scalar("SELECT AVG(rating) FROM reviews", default=0),
        "new_patients_30d": db.scalar(
            "SELECT COUNT(*) FROM users WHERE role='patient' AND created_at>=?", (to_db(now() - timedelta(days=30)),)
        ),
    }


def appointments_daily(days: int = 60, doctor_id: int | None = None) -> pd.DataFrame:
    since = (now() - timedelta(days=days)).strftime("%Y-%m-%d")
    sql = "SELECT substr(scheduled_at,1,10) AS day, status, COUNT(*) AS n FROM appointments WHERE scheduled_at>=?"
    params: list = [since]
    if doctor_id:
        sql += " AND doctor_id=?"
        params.append(doctor_id)
    df = db.frame(sql + " GROUP BY day, status ORDER BY day", params)
    if not df.empty:
        df["day"] = pd.to_datetime(df["day"])
    return df


def revenue_by_specialty() -> pd.DataFrame:
    return db.frame(
        """SELECT dp.specialty, SUM(i.total) AS revenue, COUNT(*) AS bookings
           FROM invoices i JOIN doctor_profiles dp ON dp.user_id=i.doctor_id
           WHERE i.status='paid' GROUP BY dp.specialty ORDER BY revenue DESC"""
    )


def revenue_monthly(doctor_id: int | None = None) -> pd.DataFrame:
    sql = """SELECT substr(created_at,1,7) AS month, SUM(consult_fee) AS consult, SUM(platform_fee+tax) AS platform,
                    SUM(total) AS total, COUNT(*) AS bookings
             FROM invoices WHERE status='paid'"""
    params: list = []
    if doctor_id:
        sql += " AND doctor_id=?"
        params.append(doctor_id)
    return db.frame(sql + " GROUP BY month ORDER BY month", params)


def mode_split(doctor_id: int | None = None) -> pd.DataFrame:
    sql = "SELECT mode, COUNT(*) AS n FROM appointments WHERE status IN ('confirmed','completed')"
    params: list = []
    if doctor_id:
        sql += " AND doctor_id=?"
        params.append(doctor_id)
    return db.frame(sql + " GROUP BY mode", params)


def top_doctors(limit: int = 10) -> pd.DataFrame:
    return db.frame(
        """SELECT u.full_name AS doctor, dp.specialty, dp.rating, dp.reviews_count,
                  SUM(CASE WHEN a.status='completed' THEN 1 ELSE 0 END) AS consultations,
                  COALESCE((SELECT SUM(consult_fee) FROM invoices i WHERE i.doctor_id=u.id AND i.status='paid'),0) AS earnings
           FROM users u JOIN doctor_profiles dp ON dp.user_id=u.id
           LEFT JOIN appointments a ON a.doctor_id=u.id
           WHERE dp.is_verified=1
           GROUP BY u.id, dp.user_id ORDER BY consultations DESC, dp.rating DESC LIMIT ?""",
        (limit,),
    )


def patients_by_city() -> pd.DataFrame:
    return db.frame(
        """SELECT COALESCE(NULLIF(city,''),'Unknown') AS city, COUNT(*) AS patients
           FROM users WHERE role='patient' GROUP BY 1 ORDER BY patients DESC"""
    )


def signups_monthly() -> pd.DataFrame:
    return db.frame(
        "SELECT substr(created_at,1,7) AS month, role, COUNT(*) AS n FROM users GROUP BY month, role ORDER BY month"
    )


def doctor_kpis(doctor_id: int) -> dict:
    today = now().date().isoformat()
    month = now().strftime("%Y-%m")
    return {
        "today": db.scalar(
            "SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND scheduled_at LIKE ? AND status IN ('confirmed','completed')",
            (doctor_id, f"{today}%"),
        ),
        "upcoming": db.scalar(
            "SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND status='confirmed' AND scheduled_at>=?",
            (doctor_id, to_db(now())),
        ),
        "patients": db.scalar("SELECT COUNT(DISTINCT patient_id) FROM appointments WHERE doctor_id=?", (doctor_id,)),
        "completed": db.scalar(
            "SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND status='completed'", (doctor_id,)
        ),
        "earnings_month": db.scalar(
            "SELECT SUM(consult_fee) FROM invoices WHERE doctor_id=? AND status='paid' AND created_at LIKE ?",
            (doctor_id, f"{month}%"),
        ),
        "earnings_total": db.scalar(
            "SELECT SUM(consult_fee) FROM invoices WHERE doctor_id=? AND status='paid'", (doctor_id,)
        ),
        "rating": db.scalar("SELECT rating FROM doctor_profiles WHERE user_id=?", (doctor_id,), default=0),
        "reviews": db.scalar("SELECT reviews_count FROM doctor_profiles WHERE user_id=?", (doctor_id,), default=0),
    }


def doctor_patients(doctor_id: int) -> pd.DataFrame:
    return db.frame(
        """SELECT u.id, u.full_name, u.gender, u.dob, u.city, u.phone, p.blood_group, p.chronic_conditions,
                  COUNT(a.id) AS visits,
                  MAX(CASE WHEN a.status='completed' THEN a.scheduled_at END) AS last_visit,
                  MIN(CASE WHEN a.status='confirmed' AND a.scheduled_at>=? THEN a.scheduled_at END) AS next_visit
           FROM appointments a
           JOIN users u ON u.id=a.patient_id
           LEFT JOIN patient_profiles p ON p.user_id=u.id
           WHERE a.doctor_id=?
           GROUP BY u.id, p.user_id
           ORDER BY MAX(CASE WHEN a.status='completed' THEN a.scheduled_at END) IS NULL, last_visit DESC""",
        (to_db(now()), doctor_id),
    )


def audit_frame(limit: int = 2000) -> pd.DataFrame:
    return db.frame(
        """SELECT l.id, l.created_at, COALESCE(u.full_name,'system') AS user, u.role, l.action, l.details
           FROM audit_log l LEFT JOIN users u ON u.id=l.user_id
           ORDER BY l.created_at DESC, l.id DESC LIMIT ?""",
        (limit,),
    )
