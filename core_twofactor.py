"""Two-step login (TOTP) for admins and doctors.

A time-based 6-digit code from a free authenticator app (Google Authenticator, Microsoft Authenticator,
Authy, …). Even if the password is stolen, an attacker can't sign in without the phone.

* The shared secret is encrypted at rest (core_crypto) so a database copy alone can't generate codes.
* Ten one-time backup codes cover a lost phone; each is stored only as a hash.
* Break-glass: setting TWOFACTOR_RESET = true in Secrets clears every two-step setup on the next start,
  so the clinic can never be permanently locked out.
"""
from __future__ import annotations

import hashlib
import json
import secrets

import pyotp

import core_config as config
import core_db as db
from core_comms import audit, notify

ROLES_SUPPORTED = ("admin", "doctor")
BACKUP_CODE_COUNT = 10


# ── Secrets & codes ─────────────────────────────────────────────────────────
def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=config.APP_NAME)


def qr_svg(uri: str) -> str:
    """An inline SVG QR code (no external image libraries, no network)."""
    import segno

    return segno.make(uri, error="m").svg_inline(scale=5, border=2)


def verify_code(secret: str, code: str) -> bool:
    code = (code or "").strip().replace(" ", "")
    if not (secret and code.isdigit() and len(code) == 6):
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)  # ±30s for clock drift


def _hash_code(code: str) -> str:
    return hashlib.sha256(("tmc:" + code.strip().upper()).encode()).hexdigest()


def generate_backup_codes() -> list[str]:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no look-alike characters
    return ["-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(2))
            for _ in range(BACKUP_CODE_COUNT)]


# ── Enable / disable ────────────────────────────────────────────────────────
def begin_setup(user_id: int) -> str:
    """A fresh secret, not yet active until the user confirms a code."""
    return new_secret()


def enable(user_id: int, secret: str, code: str) -> tuple[bool, str, list[str]]:
    if not verify_code(secret, code):
        return False, "That code didn't match. Check the time on your phone and try again.", []
    codes = generate_backup_codes()
    hashes = json.dumps([_hash_code(c) for c in codes])
    db.execute("UPDATE users SET totp_secret=?, totp_enabled=1, backup_codes=? WHERE id=?",
               (secret, hashes, user_id))
    audit(user_id, "2fa_enabled")
    return True, "Two-step login is on.", codes


def disable(user_id: int, by_admin: int | None = None) -> None:
    db.execute("UPDATE users SET totp_secret=NULL, totp_enabled=0, backup_codes=NULL WHERE id=?", (user_id,))
    audit(by_admin or user_id, "2fa_disabled", f"user #{user_id}")


def regenerate_backup_codes(user_id: int) -> list[str]:
    codes = generate_backup_codes()
    db.execute("UPDATE users SET backup_codes=? WHERE id=?",
               (json.dumps([_hash_code(c) for c in codes]), user_id))
    audit(user_id, "2fa_backup_codes_regenerated")
    return codes


def is_enabled(user: dict) -> bool:
    return bool(user.get("totp_enabled"))


# ── Verify at login ─────────────────────────────────────────────────────────
def check(user: dict, code: str) -> bool:
    """True if the code is a valid authenticator code or an unused backup code (which is then spent)."""
    if verify_code(user.get("totp_secret"), code):
        return True
    return _consume_backup_code(user, code)


def _consume_backup_code(user: dict, code: str) -> bool:
    raw = user.get("backup_codes")
    if not raw:
        return False
    try:
        hashes = json.loads(raw)
    except (ValueError, TypeError):
        return False
    h = _hash_code(code)
    if h not in hashes:
        return False
    hashes.remove(h)
    db.execute("UPDATE users SET backup_codes=? WHERE id=?", (json.dumps(hashes), user["id"]))
    audit(user["id"], "2fa_backup_code_used", f"{len(hashes)} codes left")
    notify(user["id"], "A backup code was used",
           f"One of your two-step backup codes was just used to sign in. {len(hashes)} codes remain.", "warning")
    return True


def backup_codes_left(user: dict) -> int:
    try:
        return len(json.loads(user.get("backup_codes") or "[]"))
    except (ValueError, TypeError):
        return 0


# ── Break-glass reset (controlled by whoever holds the hosting Secrets) ──────
def maybe_reset_all() -> int:
    """If TWOFACTOR_RESET is set in Secrets, switch two-step off for everyone (then remove the flag)."""
    if not config.get_flag("TWOFACTOR_RESET", False):
        return 0
    n = db.scalar("SELECT COUNT(*) FROM users WHERE totp_enabled=1")
    db.execute("UPDATE users SET totp_secret=NULL, totp_enabled=0, backup_codes=NULL WHERE totp_enabled=1")
    if n:
        audit(None, "2fa_reset_all", f"{n} accounts (TWOFACTOR_RESET)")
    return int(n)


def required_for(role: str) -> bool:
    """Whether the clinic requires (not just allows) two-step login for a role, via Secrets."""
    if role == "admin":
        return config.get_flag("REQUIRE_2FA_ADMIN", False)
    if role == "doctor":
        return config.get_flag("REQUIRE_2FA_DOCTOR", False)
    return False
