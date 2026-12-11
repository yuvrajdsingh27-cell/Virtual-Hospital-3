"""Authentication, registration and session handling."""
from __future__ import annotations

import random
import time
from datetime import timedelta

import streamlit as st

import core_config as config
import core_db as db
from core_comms import audit, notify
from core_security import (burn_time, clean_text, hash_password, needs_rehash, password_issues, valid_email,
                           valid_phone, verify_password)
from core_timeutil import now, parse, stamp, to_db

AVATAR_COLORS = ["#0D9488", "#4F46E5", "#DB2777", "#EA580C", "#0284C7", "#7C3AED", "#059669", "#DC2626"]


def get_user(user_id: int) -> dict | None:
    return db.query_one("SELECT * FROM users WHERE id=?", (user_id,))


def current_user() -> dict | None:
    uid = st.session_state.get("user_id")
    if not uid:
        return None
    user = get_user(uid)
    if not user or not user["is_active"]:
        st.session_state.pop("user_id", None)
        return None
    return user


GENERIC_LOGIN_ERROR = "Email or password is incorrect."


def _session_blocked() -> int:
    """Minutes left if this browser session has failed too many times recently, else 0."""
    window = config.SESSION_FAIL_WINDOW_MIN * 60
    t = time.time()
    fails = [x for x in st.session_state.get("_login_fails", []) if t - x < window]
    st.session_state["_login_fails"] = fails
    if len(fails) >= config.SESSION_MAX_FAILS:
        return int((window - (t - fails[0])) // 60) + 1
    return 0


def _note_failure() -> None:
    st.session_state.setdefault("_login_fails", []).append(time.time())
    time.sleep(1.0)  # slows down password guessing


def login(email: str, password: str) -> tuple[str, str]:
    """Check the password. Returns (status, message); status is "ok", "2fa" (code needed) or "error"."""
    import core_twofactor as twofactor

    email = (email or "").strip().lower()[:254]
    password = password or ""
    wait = _session_blocked()
    if wait:
        return "error", f"Too many sign-in attempts. Please wait {wait} min and try again."
    if not email or not password or len(password) > config.MAX_PASSWORD_LEN:
        _note_failure()
        return "error", GENERIC_LOGIN_ERROR
    user = db.query_one("SELECT * FROM users WHERE email=?", (email,))
    if not user:
        burn_time(password)  # same delay as a real check, so emails can't be probed
        _note_failure()
        return "error", GENERIC_LOGIN_ERROR
    locked = parse(user["locked_until"])
    if locked and locked > now():
        mins = int((locked - now()).total_seconds() // 60) + 1
        _note_failure()
        return "error", f"Too many failed attempts. Try again in {mins} min."
    if not verify_password(password, user["password_hash"]):
        failed = user["failed_logins"] + 1
        lock = None
        if failed >= config.MAX_FAILED_LOGINS:
            lock = to_db(now() + timedelta(minutes=config.LOCKOUT_MINUTES))
            failed = 0
        db.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (failed, lock, user["id"]))
        audit(user["id"], "login_failed", email)
        _note_failure()
        if lock:
            return "error", f"Too many failed attempts. Try again in {config.LOCKOUT_MINUTES} min."
        return "error", GENERIC_LOGIN_ERROR
    if not user["is_active"]:
        return "error", "This account has been deactivated. Contact support."
    if user["role"] != "admin" and not db.setup_complete():
        return "error", "The portal isn't open yet. Please try again soon."
    rehash = hash_password(password) if needs_rehash(user["password_hash"]) else None
    if twofactor.is_enabled(user):
        # password was right, but we don't sign in until the 6-digit code is verified
        st.session_state["_pending_2fa"] = {"uid": user["id"], "exp": time.time() + 300, "rehash": rehash}
        return "2fa", "Enter the 6-digit code from your authenticator app."
    _finalize_login(user, rehash)
    return "ok", f"Welcome back, {user['full_name'].split()[0]}!"


def complete_2fa(code: str) -> tuple[str, str]:
    """Second step of sign-in: verify the authenticator code (or a backup code)."""
    import core_twofactor as twofactor

    p = st.session_state.get("_pending_2fa")
    if not p or p.get("exp", 0) < time.time():
        st.session_state.pop("_pending_2fa", None)
        return "error", "Your sign-in timed out. Please enter your email and password again."
    if _session_blocked():
        return "error", "Too many attempts. Please wait a few minutes and start again."
    user = db.query_one("SELECT * FROM users WHERE id=?", (p["uid"],))
    if not user or not user["is_active"]:
        st.session_state.pop("_pending_2fa", None)
        return "error", "Please sign in again."
    if twofactor.check(user, code):
        _finalize_login(user, p.get("rehash"))
        return "ok", f"Welcome back, {user['full_name'].split()[0]}!"
    _note_failure()
    audit(user["id"], "2fa_failed")
    return "error", "That code didn't match. Try again, or use one of your backup codes."


def pending_2fa() -> bool:
    p = st.session_state.get("_pending_2fa")
    return bool(p and p.get("exp", 0) >= time.time())


def cancel_2fa() -> None:
    st.session_state.pop("_pending_2fa", None)


def _finalize_login(user: dict, rehash: str | None = None) -> None:
    db.execute(
        "UPDATE users SET failed_logins=0, locked_until=NULL, last_login=?, password_hash=? WHERE id=?",
        (stamp(), rehash or user["password_hash"], user["id"]),
    )
    audit(user["id"], "login", user["role"])
    # fresh session on sign-in: nothing from before the login carries over
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.session_state["user_id"] = user["id"]
    st.session_state["_last_seen"] = time.time()
    st.session_state["_login_at"] = time.time()


def check_idle() -> bool:
    """Sign out a user who has been idle too long, or whose session is simply too old."""
    t = time.time()
    uid = st.session_state.get("user_id")
    last = st.session_state.get("_last_seen")
    started = st.session_state.get("_login_at", last)
    too_idle = last and t - last > config.IDLE_TIMEOUT_MINUTES * 60
    too_old = started and t - started > config.SESSION_MAX_HOURS * 3600
    if uid and (too_idle or too_old):
        logout()
        st.session_state["_timed_out"] = True
        return True
    st.session_state["_last_seen"] = t
    return False


def logout() -> None:
    uid = st.session_state.get("user_id")
    if uid:
        audit(uid, "logout")
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def register(
    role: str,
    full_name: str,
    email: str,
    password: str,
    phone: str = "",
    gender: str | None = None,
    dob: str | None = None,
    city: str = "",
    doctor: dict | None = None,
) -> tuple[bool, str]:
    full_name, email = clean_text(full_name, 80), (email or "").strip().lower()[:254]
    phone, city = clean_text(phone, 20), clean_text(city, 60)
    if doctor:
        doctor = {**doctor, **{k: clean_text(doctor.get(k), n) for k, n in
                               (("qualification", 120), ("languages", 120), ("license_no", 60),
                                ("hospital", 120), ("bio", 1500)) if doctor.get(k) is not None}}
    if role not in ("patient", "doctor"):
        return False, "Invalid role."
    if not db.setup_complete():
        return False, "Registration opens soon. Please try again later."
    if len(full_name) < 3:
        return False, "Please enter your full name."
    if not valid_email(email):
        return False, "Please enter a valid email address."
    if not valid_phone(phone):
        return False, "Please enter a valid phone number."
    issues = password_issues(password)
    if issues:
        return False, "Password needs " + ", ".join(issues) + "."
    if db.query_one("SELECT id FROM users WHERE email=?", (email,)):
        return False, "An account with this email already exists."
    if role == "doctor":
        doctor = doctor or {}
        if not doctor.get("license_no"):
            return False, "Medical registration / licence number is required for doctors."
        if doctor.get("specialty") not in config.SPECIALTIES:
            return False, "Please choose a specialty."

    uid = db.execute(
        """INSERT INTO users (role, full_name, email, phone, password_hash, gender, dob, city,
                              avatar_color, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (role, full_name, email, phone.strip(), hash_password(password), gender, dob, city.strip(),
         random.choice(AVATAR_COLORS), stamp()),
    )
    if role == "patient":
        db.execute("INSERT INTO patient_profiles (user_id, blood_group) VALUES (?, 'Unknown')", (uid,))
        notify(uid, f"Welcome to {config.APP_NAME}!", "Complete your health profile to get better care.", "success")
    else:
        d = doctor or {}
        db.execute(
            """INSERT INTO doctor_profiles (user_id, specialty, qualification, experience_years, fee,
                                            languages, license_no, hospital, bio, is_verified)
               VALUES (?,?,?,?,?,?,?,?,?,0)""",
            (uid, d.get("specialty"), d.get("qualification", ""), int(d.get("experience_years") or 0),
             float(d.get("fee") or 500), d.get("languages", "English"), d.get("license_no"),
             d.get("hospital", ""), d.get("bio", "")),
        )
        # sensible default schedule: Mon–Sat 10:00–13:00 and 17:00–20:00
        rows = []
        for wd in range(6):
            rows.append((uid, wd, "10:00", "13:00", 30))
            rows.append((uid, wd, "17:00", "20:00", 30))
        db.executemany(
            "INSERT INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?,?,?,?,?)",
            rows,
        )
        notify(uid, "Verification pending", "An administrator will verify your licence shortly.", "warning")
        for admin in db.query("SELECT id FROM users WHERE role='admin'"):
            notify(admin["id"], "New doctor awaiting verification", f"{full_name} · {d.get('specialty')}", "warning")
    audit(uid, "register", role)
    return True, "Account created. You can sign in now."


def change_password(user_id: int, current: str, new: str) -> tuple[bool, str]:
    user = get_user(user_id)
    if not user or not verify_password(current, user["password_hash"]):
        return False, "Current password is incorrect."
    issues = password_issues(new)
    if issues:
        return False, "New password needs " + ", ".join(issues) + "."
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new), user_id))
    audit(user_id, "password_changed")
    return True, "Password updated."
