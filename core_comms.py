"""Messaging, notifications and the audit trail."""
from __future__ import annotations

import core_db as db
from core_timeutil import stamp


# ── Audit ───────────────────────────────────────────────────────────────────
def audit(user_id: int | None, action: str, details: str = "") -> None:
    db.execute(
        "INSERT INTO audit_log (user_id, action, details, created_at) VALUES (?,?,?,?)",
        (user_id, action, details, stamp()),
    )


# ── Notifications ───────────────────────────────────────────────────────────
def notify(user_id: int, title: str, body: str = "", kind: str = "info") -> None:
    db.execute(
        "INSERT INTO notifications (user_id, title, body, kind, created_at) VALUES (?,?,?,?,?)",
        (user_id, title, body, kind, stamp()),
    )


def notifications(user_id: int, limit: int = 100) -> list[dict]:
    return db.query(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    )


def unread_notifications(user_id: int) -> int:
    return db.scalar("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0", (user_id,))


def mark_notifications_read(user_id: int) -> None:
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))


def clear_notifications(user_id: int) -> None:
    db.execute("DELETE FROM notifications WHERE user_id=?", (user_id,))


# ── Messages ────────────────────────────────────────────────────────────────
def send_message(sender_id: int, receiver_id: int, body: str) -> None:
    body = body.strip()
    if not body:
        return
    db.execute(
        "INSERT INTO messages (sender_id, receiver_id, body, created_at) VALUES (?,?,?,?)",
        (sender_id, receiver_id, body[:4000], stamp()),
    )


def conversation(user_id: int, other_id: int, limit: int = 300) -> list[dict]:
    rows = db.query(
        """SELECT * FROM messages
           WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?)
           ORDER BY created_at DESC, id DESC LIMIT ?""",
        (user_id, other_id, other_id, user_id, limit),
    )
    return list(reversed(rows))


def mark_conversation_read(user_id: int, other_id: int) -> None:
    db.execute(
        "UPDATE messages SET is_read=1 WHERE receiver_id=? AND sender_id=? AND is_read=0",
        (user_id, other_id),
    )


def unread_messages(user_id: int) -> int:
    return db.scalar("SELECT COUNT(*) FROM messages WHERE receiver_id=? AND is_read=0", (user_id,))


def contacts(user: dict) -> list[dict]:
    """People this user may message: anyone they share an appointment with."""
    if user["role"] == "patient":
        other_col, own_col = "doctor_id", "patient_id"
    elif user["role"] == "doctor":
        other_col, own_col = "patient_id", "doctor_id"
    else:
        return []
    rows = db.query(
        f"""
        SELECT u.id, u.full_name, u.avatar_color, u.role,
               dp.specialty,
               (SELECT COUNT(*) FROM messages m
                 WHERE m.sender_id=u.id AND m.receiver_id=? AND m.is_read=0) AS unread,
               (SELECT MAX(created_at) FROM messages m
                 WHERE (m.sender_id=u.id AND m.receiver_id=?)
                    OR (m.sender_id=? AND m.receiver_id=u.id)) AS last_at,
               (SELECT body FROM messages m
                 WHERE (m.sender_id=u.id AND m.receiver_id=?)
                    OR (m.sender_id=? AND m.receiver_id=u.id)
                 ORDER BY created_at DESC, id DESC LIMIT 1) AS last_body
        FROM users u
        LEFT JOIN doctor_profiles dp ON dp.user_id = u.id
        WHERE u.id IN (SELECT DISTINCT {other_col} FROM appointments WHERE {own_col}=?)
          AND u.is_active = 1
        """,
        (user["id"],) * 6,
    )
    rows.sort(key=lambda r: (r["last_at"] or ""), reverse=True)
    return rows
