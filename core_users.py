"""Profiles, doctor directory and user administration."""
from __future__ import annotations

import pandas as pd

import core_db as db
from core_comms import audit, notify
from core_timeutil import age_from_dob


# ── Profiles ────────────────────────────────────────────────────────────────
def patient_profile(user_id: int) -> dict:
    row = db.query_one(
        """SELECT u.*, p.blood_group, p.height_cm, p.weight_kg, p.allergies, p.chronic_conditions,
                  p.current_medications, p.emergency_contact
           FROM users u LEFT JOIN patient_profiles p ON p.user_id=u.id WHERE u.id=?""",
        (user_id,),
    ) or {}
    row["age"] = age_from_dob(row.get("dob"))
    h, w = row.get("height_cm"), row.get("weight_kg")
    row["bmi"] = round(w / ((h / 100) ** 2), 1) if h and w else None
    return row


def doctor_profile(user_id: int) -> dict:
    return db.query_one(
        """SELECT u.*, d.specialty, d.qualification, d.experience_years, d.fee, d.languages, d.bio,
                  d.license_no, d.hospital, d.rating, d.reviews_count, d.is_verified
           FROM users u JOIN doctor_profiles d ON d.user_id=u.id WHERE u.id=?""",
        (user_id,),
    ) or {}


def update_basic(user_id: int, full_name: str, phone: str, gender: str | None, dob: str | None, city: str) -> None:
    db.execute(
        "UPDATE users SET full_name=?, phone=?, gender=?, dob=?, city=? WHERE id=?",
        (full_name.strip(), phone.strip(), gender, dob, city.strip(), user_id),
    )
    audit(user_id, "profile_updated")


def update_patient_profile(user_id: int, **fields) -> None:
    db.execute(
        """INSERT INTO patient_profiles (user_id, blood_group, height_cm, weight_kg, allergies,
                                         chronic_conditions, current_medications, emergency_contact)
           VALUES (:uid,:blood_group,:height_cm,:weight_kg,:allergies,:chronic_conditions,
                   :current_medications,:emergency_contact)
           ON CONFLICT(user_id) DO UPDATE SET
             blood_group=excluded.blood_group, height_cm=excluded.height_cm,
             weight_kg=excluded.weight_kg, allergies=excluded.allergies,
             chronic_conditions=excluded.chronic_conditions,
             current_medications=excluded.current_medications,
             emergency_contact=excluded.emergency_contact""",
        {"uid": user_id, **fields},
    )
    audit(user_id, "medical_profile_updated")


def update_doctor_profile(user_id: int, **fields) -> None:
    db.execute(
        """UPDATE doctor_profiles SET qualification=:qualification, experience_years=:experience_years,
               fee=:fee, languages=:languages, bio=:bio, hospital=:hospital
           WHERE user_id=:uid""",
        {"uid": user_id, **fields},
    )
    audit(user_id, "doctor_profile_updated")


# ── Doctor directory ────────────────────────────────────────────────────────
def list_doctors(
    specialty: str | None = None,
    search: str = "",
    max_fee: float | None = None,
    min_rating: float = 0,
    language: str | None = None,
    sort: str = "Top rated",
) -> list[dict]:
    sql = """SELECT u.id, u.full_name, u.city, u.gender, u.avatar_color, d.*
             FROM users u JOIN doctor_profiles d ON d.user_id=u.id
             WHERE u.is_active=1 AND d.is_verified=1"""
    params: list = []
    if specialty and specialty != "All specialties":
        sql += " AND d.specialty=?"
        params.append(specialty)
    if search:
        sql += " AND (u.full_name LIKE ? OR d.specialty LIKE ? OR d.hospital LIKE ? OR u.city LIKE ?)"
        params += [f"%{search}%"] * 4
    if max_fee:
        sql += " AND d.fee<=?"
        params.append(max_fee)
    if min_rating:
        sql += " AND d.rating>=?"
        params.append(min_rating)
    if language and language != "Any language":
        sql += " AND d.languages LIKE ?"
        params.append(f"%{language}%")
    order = {
        "Top rated": "d.rating DESC, d.reviews_count DESC",
        "Most experienced": "d.experience_years DESC",
        "Fee: low to high": "d.fee ASC",
        "Fee: high to low": "d.fee DESC",
    }.get(sort, "d.rating DESC")
    sql += f" ORDER BY {order}"
    return db.query(sql, params)


def languages_offered() -> list[str]:
    langs: set[str] = set()
    for r in db.query("SELECT languages FROM doctor_profiles WHERE is_verified=1"):
        for part in (r["languages"] or "").split(","):
            if part.strip():
                langs.add(part.strip())
    return sorted(langs)


def doctor_reviews(doctor_id: int, limit: int = 20) -> list[dict]:
    return db.query(
        """SELECT r.*, u.full_name AS patient_name FROM reviews r
           JOIN users u ON u.id=r.patient_id WHERE r.doctor_id=?
           ORDER BY r.created_at DESC LIMIT ?""",
        (doctor_id, limit),
    )


# ── Availability ────────────────────────────────────────────────────────────
def availability_frame(doctor_id: int) -> pd.DataFrame:
    return db.frame(
        "SELECT weekday, start_time, end_time, slot_minutes FROM availability WHERE doctor_id=? ORDER BY weekday, start_time",
        (doctor_id,),
    )


def save_availability(doctor_id: int, rows: list[tuple[int, str, str, int]]) -> None:
    with db.get_conn() as conn:
        conn.execute("DELETE FROM availability WHERE doctor_id=?", (doctor_id,))
        conn.executemany(
            "INSERT INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?,?,?,?,?)",
            [(doctor_id, *r) for r in rows],
        )
    audit(doctor_id, "availability_updated", f"{len(rows)} blocks")


# ── Administration ──────────────────────────────────────────────────────────
def all_users_frame() -> pd.DataFrame:
    return db.frame(
        """SELECT u.id, u.full_name, u.email, u.role, u.phone, u.city, u.is_active, u.created_at, u.last_login,
                  d.specialty, d.is_verified
           FROM users u LEFT JOIN doctor_profiles d ON d.user_id=u.id
           ORDER BY u.created_at DESC"""
    )


def _require_admin(admin_id: int) -> None:
    """Second safety check: admin actions run only for an active administrator."""
    row = db.query_one("SELECT role, is_active FROM users WHERE id=?", (admin_id,))
    if not row or row["role"] != "admin" or not row["is_active"]:
        raise PermissionError("Administrator access required.")


def set_active(admin_id: int, user_id: int, active: bool) -> None:
    _require_admin(admin_id)
    if not active:
        target = db.query_one("SELECT role FROM users WHERE id=?", (user_id,))
        from core_seed import active_admins

        if target and target["role"] == "admin" and active_admins() <= 1:
            raise ValueError("You can't deactivate the last administrator.")
    db.execute("UPDATE users SET is_active=? WHERE id=?", (1 if active else 0, user_id))
    audit(admin_id, "user_activated" if active else "user_deactivated", f"user #{user_id}")


def admin_set_password(admin_id: int, user_id: int, new_password: str) -> tuple[bool, str]:
    """Administrator sets a temporary password for a user who has forgotten theirs."""
    from core_security import hash_password, password_issues

    _require_admin(admin_id)
    issues = password_issues(new_password)
    if issues:
        return False, "Temporary password needs " + ", ".join(issues) + "."
    db.execute("UPDATE users SET password_hash=?, failed_logins=0, locked_until=NULL WHERE id=?",
               (hash_password(new_password), user_id))
    notify(user_id, "Your password was reset", "Sign in with the temporary password from your clinic, then change it "
           "under Profile & settings.", "warning")
    audit(admin_id, "password_reset_by_admin", f"user #{user_id}")
    return True, "Temporary password set. Share it privately and ask the user to change it after signing in."


def pending_doctors() -> list[dict]:
    return db.query(
        """SELECT u.id, u.full_name, u.email, u.phone, u.city, u.created_at, d.*
           FROM users u JOIN doctor_profiles d ON d.user_id=u.id
           WHERE d.is_verified=0 AND u.is_active=1 ORDER BY u.created_at"""
    )


def verify_doctor(admin_id: int, doctor_id: int, approve: bool, note: str = "") -> None:
    _require_admin(admin_id)
    if approve:
        db.execute("UPDATE doctor_profiles SET is_verified=1 WHERE user_id=?", (doctor_id,))
        notify(doctor_id, "You're verified!", "Your profile is now live and patients can book you.", "success")
        audit(admin_id, "doctor_verified", f"doctor #{doctor_id}")
    else:
        db.execute("UPDATE users SET is_active=0 WHERE id=?", (doctor_id,))
        notify(doctor_id, "Verification declined", note or "Please contact support.", "error")
        audit(admin_id, "doctor_rejected", f"doctor #{doctor_id}: {note}")
