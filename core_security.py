"""Password hashing (PBKDF2-SHA256) and input validation."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from core_config import PBKDF2_ITERATIONS

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9 ()-]{7,18}$")


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def needs_rehash(stored: str) -> bool:
    """True when a stored hash uses fewer iterations than the current setting."""
    try:
        algo, iterations, _salt, _digest = stored.split("$")
        return algo != "pbkdf2_sha256" or int(iterations) < PBKDF2_ITERATIONS
    except (ValueError, AttributeError):
        return True


# A throwaway hash so a login for an unknown email takes as long as a real one
_DUMMY_HASH = None


def burn_time(password: str) -> None:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("not-a-real-password")
    verify_password(password, _DUMMY_HASH)


def clean_text(value, limit: int = 200) -> str:
    """Trim, drop control characters and cap the length of free text."""
    text = "".join(ch for ch in str(value or "") if ch in "\n\t" or ord(ch) >= 32)
    return text.strip()[:limit]


# File types allowed in the health-record vault, checked by their real content,
# not by the name or the type the browser claims.
_SIGNATURES = [
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
]


def sniff_upload(data: bytes) -> tuple[str, str] | None:
    """Return (mime, extension) for an allowed file, or None if it isn't one."""
    for magic, mime, ext in _SIGNATURES:
        if data.startswith(magic):
            return mime, ext
    if b"\x00" in data[:4096]:
        return None
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return "text/plain", "txt"


def safe_filename(name: str, ext: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9 ._-]", "_", (name or "file").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])
    stem = stem.rsplit(".", 1)[0].strip(" ._") or "file"
    return f"{stem[:80]}.{ext}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, AttributeError):
        return False


def password_issues(password: str) -> list[str]:
    issues = []
    if len(password) > 128:
        issues.append("at most 128 characters")
    if len(password) < 8:
        issues.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        issues.append("an uppercase letter")
    if not re.search(r"[a-z]", password):
        issues.append("a lowercase letter")
    if not re.search(r"\d", password):
        issues.append("a number")
    if not re.search(r"[^A-Za-z0-9]", password):
        issues.append("a symbol")
    return issues


def password_strength(password: str) -> tuple[int, str]:
    """Return (score 0-4, label)."""
    score = 5 - len(password_issues(password))
    if len(password) >= 12:
        score += 1
    score = max(0, min(score - 2, 4)) if password else 0
    labels = ["Very weak", "Weak", "Fair", "Strong", "Excellent"]
    return score, labels[score]


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email.strip()))


def valid_phone(phone: str) -> bool:
    return not phone or bool(PHONE_RE.match(phone.strip()))


def new_token(n: int = 8) -> str:
    return secrets.token_urlsafe(n)
