"""App-level encryption for sensitive health data (AES-256-GCM).

Set DATA_KEY in Secrets to switch it on. With a key, the fields listed in SENSITIVE are encrypted
before they reach the database and decrypted when they are read back, so a copy of the database on
its own reveals no clinical notes, messages, reasons for visit or uploaded files.

Keep DATA_KEY safe and never change it: data saved with one key cannot be read with another.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
from functools import lru_cache
from typing import Any

import core_config as config

PREFIX = "enc1:"
BPREFIX = PREFIX.encode()
UNREADABLE = "🔒 [encrypted — the DATA_KEY in Secrets is missing or wrong]"

# table -> (primary key, encrypted columns)
SENSITIVE: dict[str, tuple[str, tuple[str, ...]]] = {
    "appointments": ("id", ("reason", "cancel_reason")),
    "consultations": ("id", ("subjective", "objective", "assessment", "plan", "diagnosis")),
    "prescriptions": ("id", ("diagnosis", "advice")),
    "prescription_items": ("id", ("medicine", "instructions")),
    "patient_profiles": ("user_id", ("allergies", "chronic_conditions", "current_medications", "emergency_contact")),
    "vitals": ("id", ("notes",)),
    "records": ("id", ("title", "notes", "data")),
    "messages": ("id", ("body",)),
    "notifications": ("id", ("title", "body")),
    "audit_log": ("id", ("details",)),
    "users": ("id", ("totp_secret",)),
}
BLOB_COLUMNS = {("records", "data")}


# ── Key handling ────────────────────────────────────────────────────────────
def new_key() -> str:
    """A fresh random key to paste into Secrets as DATA_KEY."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


@lru_cache(maxsize=4)
def _load(raw: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        key = base64.urlsafe_b64decode(raw.strip() + "=" * (-len(raw.strip()) % 4))
    except (ValueError, TypeError):
        return None
    if len(key) != 32:
        return None
    return AESGCM(key)


def _cipher():
    raw = config.DATA_KEY
    return _load(raw) if raw else None


def enabled() -> bool:
    return _cipher() is not None


def key_problem() -> str | None:
    """Plain-language problem with DATA_KEY, or None if it is fine (or simply not set)."""
    if config.DATA_KEY and _cipher() is None:
        return "DATA_KEY in Secrets is not a valid key. Copy the full key again, without spaces."
    return None


def fingerprint() -> str | None:
    if not enabled():
        return None
    return hashlib.sha256(b"telemed-key-check:" + config.DATA_KEY.strip().encode()).hexdigest()[:16]


# ── Encrypt / decrypt single values ─────────────────────────────────────────
def seal(value: Any) -> Any:
    aes = _cipher()
    if aes is None or value is None:
        return value
    if isinstance(value, memoryview):
        value = bytes(value)
    if isinstance(value, (bytes, bytearray)):
        if bytes(value[:5]) == BPREFIX or not value:
            return bytes(value)
        nonce = os.urandom(12)
        return BPREFIX + nonce + aes.encrypt(nonce, bytes(value), None)
    if isinstance(value, str):
        if not value or value.startswith(PREFIX):
            return value
        nonce = os.urandom(12)
        blob = nonce + aes.encrypt(nonce, value.encode("utf-8"), None)
        return PREFIX + base64.b64encode(blob).decode("ascii")
    return value


def open_value(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(PREFIX):
        aes = _cipher()
        try:
            blob = base64.b64decode(value[len(PREFIX):])
            return aes.decrypt(blob[:12], blob[12:], None).decode("utf-8")
        except Exception:
            return UNREADABLE
    if isinstance(value, memoryview):
        value = bytes(value)
    if isinstance(value, (bytes, bytearray)) and bytes(value[:5]) == BPREFIX:
        aes = _cipher()
        try:
            return aes.decrypt(bytes(value[5:17]), bytes(value[17:]), None)
        except Exception:
            return UNREADABLE.encode("utf-8")
    return value


def open_row(row: dict) -> dict:
    for k, v in row.items():
        if isinstance(v, (str, bytes, bytearray, memoryview)):
            row[k] = open_value(v)
    return row


def open_frame(df):
    from pandas.api.types import is_object_dtype, is_string_dtype

    for col in df.columns:
        s = df[col]
        if is_object_dtype(s.dtype) or is_string_dtype(s.dtype):  # pandas 3 uses a "str" dtype for text
            if s.map(lambda v: (isinstance(v, str) and v.startswith(PREFIX))
                     or (isinstance(v, (bytes, bytearray)) and bytes(v[:5]) == BPREFIX)).any():
                df[col] = s.map(open_value)
    return df


# ── Automatic encryption of write statements ────────────────────────────────
_INSERT_RE = re.compile(r"^\s*INSERT\s+INTO\s+(\w+)\s*\(([^)]*)\)\s*VALUES\s*\((.*?)\)\s*(ON\s+CONFLICT\b.*)?$",
                        re.I | re.S)
_UPDATE_RE = re.compile(r"^\s*UPDATE\s+(\w+)\s+SET\s+(.*?)(\s+WHERE\s+.*)?$", re.I | re.S)


def _split(text: str) -> list[str]:
    """Split on top-level commas, ignoring commas inside quotes or brackets."""
    out, buf, depth, quote = [], [], 0, False
    for ch in text:
        if ch == "'":
            quote = not quote
        elif not quote and ch == "(":
            depth += 1
        elif not quote and ch == ")":
            depth -= 1
        if ch == "," and not quote and depth == 0:
            out.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf).strip())
    return out


@lru_cache(maxsize=512)
def _plan(sql: str) -> tuple[frozenset, frozenset]:
    """Which positional indexes / named parameters of a write statement hold sensitive columns."""
    m = _INSERT_RE.match(sql)
    if m:
        table, cols, vals = m.group(1).lower(), _split(m.group(2)), _split(m.group(3))
        pairs = list(zip([c.strip().lower() for c in cols], vals))
    else:
        m = _UPDATE_RE.match(sql)
        if not m:
            return frozenset(), frozenset()
        table = m.group(1).lower()
        pairs = []
        for part in _split(m.group(2)):
            if "=" in part:
                col, expr = part.split("=", 1)
                pairs.append((col.strip().lower(), expr.strip()))
    if table not in SENSITIVE:
        return frozenset(), frozenset()
    secret_cols = set(SENSITIVE[table][1])
    positions, names, idx = set(), set(), 0
    for col, expr in pairs:
        if expr == "?":
            if col in secret_cols:
                positions.add(idx)
            idx += 1
        elif expr.startswith(":"):
            if col in secret_cols:
                names.add(expr[1:])
        else:
            idx += expr.count("?")  # literal or expression; keep counting placeholders
    return frozenset(positions), frozenset(names)


def seal_params(sql: str, params: Any) -> Any:
    if not enabled() or not params:
        return params
    positions, names = _plan(sql)
    if isinstance(params, dict):
        if not names:
            return params
        return {k: (seal(v) if k in names else v) for k, v in params.items()}
    if not positions:
        return params
    return tuple(seal(v) if i in positions else v for i, v in enumerate(params))


# ── One-off: encrypt anything still stored as plain text ────────────────────
def encrypt_existing() -> int:
    """Encrypt plain-text values in the sensitive columns. Safe to run on every start-up."""
    import core_db as db

    if not enabled():
        return 0
    saved = db.get_meta("data_key_fingerprint")
    if saved and saved != fingerprint():
        return 0  # a different key than before: don't mix keys; the admin panel explains the problem
    changed = 0
    for table, (pk, cols) in SENSITIVE.items():
        for col in cols:
            if (table, col) in BLOB_COLUMNS:
                if db.backend() == "postgres":
                    cond = f"{col} IS NOT NULL AND substring({col} from 1 for 5) <> decode('656e63313a', 'hex')"
                else:
                    cond = f"{col} IS NOT NULL AND substr({col}, 1, 5) <> X'656E63313A'"
            else:
                cond = f"{col} IS NOT NULL AND {col} <> '' AND {col} NOT LIKE 'enc1:%'"
            ids = [r[pk] for r in db.query(f"SELECT {pk} FROM {table} WHERE {cond}")]
            for i in ids:
                with db.get_conn() as conn:
                    row = conn.execute(f"SELECT {col} FROM {table} WHERE {pk}=?", (i,)).fetchone()
                    value = row[col] if isinstance(row, dict) else row[0]
                    conn.execute(f"UPDATE {table} SET {col}=? WHERE {pk}=?", (value, i))  # sealed on the way in
                changed += 1
    if not saved:
        db.set_meta("data_key_fingerprint", fingerprint())
    return changed


def key_matches_database() -> bool:
    import core_db as db

    saved = db.get_meta("data_key_fingerprint")
    return not saved or saved == fingerprint()
