"""Storage layer.

Two backends, same SQL:
* SQLite file (default) - fine for demos; on free Streamlit Cloud it is wiped when the app restarts.
* PostgreSQL (set DATABASE_URL in Secrets, e.g. a Neon database) - permanent, encrypted at rest by the
  provider, and always reached over TLS.

Sensitive health fields are additionally encrypted by the app itself (see core_crypto); every value read
back through this module is decrypted automatically.
"""
from __future__ import annotations

import atexit
import contextlib
import re
import sqlite3
import threading
import time
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Iterable, Iterator

import pandas as pd

import core_config as config
import core_crypto as crypto

try:  # the Postgres driver is only needed when DATABASE_URL is set
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover
    psycopg = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    role            TEXT NOT NULL CHECK (role IN ('patient','doctor','admin')),
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone           TEXT,
    password_hash   TEXT NOT NULL,
    gender          TEXT,
    dob             TEXT,
    city            TEXT,
    avatar_color    TEXT DEFAULT '#0D9488',
    is_active       INTEGER NOT NULL DEFAULT 1,
    failed_logins   INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    last_login      TEXT,
    totp_secret     TEXT,
    totp_enabled    INTEGER NOT NULL DEFAULT 0,
    backup_codes    TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_profiles (
    user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    blood_group         TEXT,
    height_cm           REAL,
    weight_kg           REAL,
    allergies           TEXT,
    chronic_conditions  TEXT,
    current_medications TEXT,
    emergency_contact   TEXT
);

CREATE TABLE IF NOT EXISTS doctor_profiles (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    specialty        TEXT NOT NULL,
    qualification    TEXT,
    experience_years INTEGER DEFAULT 0,
    fee              REAL NOT NULL DEFAULT 500,
    languages        TEXT,
    bio              TEXT,
    license_no       TEXT,
    hospital         TEXT,
    rating           REAL DEFAULT 0,
    reviews_count    INTEGER DEFAULT 0,
    is_verified      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS availability (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    weekday      INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    start_time   TEXT NOT NULL,
    end_time     TEXT NOT NULL,
    slot_minutes INTEGER NOT NULL DEFAULT 30
);

CREATE TABLE IF NOT EXISTS appointments (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheduled_at   TEXT NOT NULL,
    duration       INTEGER NOT NULL DEFAULT 30,
    mode           TEXT NOT NULL DEFAULT 'video',
    reason         TEXT,
    status         TEXT NOT NULL DEFAULT 'confirmed'
                   CHECK (status IN ('pending','confirmed','completed','cancelled','no_show')),
    room_id        TEXT,
    fee            REAL NOT NULL DEFAULT 0,
    payment_status TEXT NOT NULL DEFAULT 'paid',
    cancel_reason  TEXT,
    cancelled_by   TEXT,
    created_at     TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_slot
    ON appointments(doctor_id, scheduled_at) WHERE status IN ('pending','confirmed');
CREATE INDEX IF NOT EXISTS ix_appt_patient ON appointments(patient_id, scheduled_at);
CREATE INDEX IF NOT EXISTS ix_appt_doctor ON appointments(doctor_id, scheduled_at);

CREATE TABLE IF NOT EXISTS consultations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id  INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE CASCADE,
    subjective      TEXT,
    objective       TEXT,
    assessment      TEXT,
    plan            TEXT,
    diagnosis       TEXT,
    follow_up_date  TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id  INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
    patient_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    diagnosis       TEXT,
    advice          TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescription_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
    medicine        TEXT NOT NULL,
    dosage          TEXT,
    frequency       TEXT,
    duration        TEXT,
    instructions    TEXT
);

CREATE TABLE IF NOT EXISTS vitals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recorded_at TEXT NOT NULL,
    systolic    INTEGER,
    diastolic   INTEGER,
    heart_rate  INTEGER,
    glucose     REAL,
    spo2        INTEGER,
    temperature REAL,
    weight      REAL,
    notes       TEXT
);
CREATE INDEX IF NOT EXISTS ix_vitals_patient ON vitals(patient_id, recorded_at);

CREATE TABLE IF NOT EXISTS records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    category    TEXT,
    filename    TEXT,
    mime        TEXT,
    size_bytes  INTEGER,
    data        BLOB,
    notes       TEXT,
    uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body        TEXT NOT NULL,
    is_read     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_msg_pair ON messages(sender_id, receiver_id, created_at);

CREATE TABLE IF NOT EXISTS reviews (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE CASCADE,
    patient_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating         INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment        TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no     TEXT NOT NULL UNIQUE,
    appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
    patient_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    consult_fee    REAL NOT NULL,
    platform_fee   REAL NOT NULL,
    tax            REAL NOT NULL,
    total          REAL NOT NULL,
    method         TEXT,
    status         TEXT NOT NULL DEFAULT 'paid' CHECK (status IN ('paid','refunded','pending')),
    txn_ref        TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    body       TEXT,
    kind       TEXT DEFAULT 'info',
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    action     TEXT NOT NULL,
    details    TEXT,
    prev_hash  TEXT,
    row_hash   TEXT,
    created_at TEXT NOT NULL
);
"""


# Tables whose primary key is "id" (Postgres returns new ids with RETURNING id)
_NO_ID_TABLES = {"patient_profiles", "doctor_profiles", "app_meta"}

IntegrityError: tuple = (sqlite3.IntegrityError,) + ((psycopg.IntegrityError,) if psycopg else ())


def backend() -> str:
    return "postgres" if config.DATABASE_URL else "sqlite"


def is_permanent() -> bool:
    return backend() == "postgres"


def setup_complete() -> bool:
    """Live portal is open to patients and doctors only once storage is permanent and health data is encrypted."""
    if config.DEMO_MODE:
        return True
    storage_ok = is_permanent() or config.ALLOW_LOCAL_DATABASE
    return storage_ok and crypto.enabled() and crypto.key_matches_database()


def connection_encrypted() -> bool:
    m = re.search(r"sslmode=(\w[\w-]*)", _conninfo()) if is_permanent() else None
    return bool(m) and m.group(1) not in ("disable", "allow", "prefer")


# ── Postgres helpers ────────────────────────────────────────────────────────
def _pg_schema() -> str:
    sql = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql)
    sql = re.sub(r"\bBLOB\b", "BYTEA", sql)
    return sql.replace(" COLLATE NOCASE", "")


@lru_cache(maxsize=512)
def _pg_sql(sql: str) -> str:
    """Translate the app's SQLite-style SQL to Postgres placeholders and rules."""
    out = sql.replace("%", "%%")
    out = out.replace("?", "%s")
    out = re.sub(r"(?<![:\w]):([A-Za-z_]\w*)", r"%(\1)s", out)
    out = re.sub(r"\bLIKE\b", "ILIKE", out)  # SQLite LIKE ignores case; keep that behaviour
    return out


def _adapt(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, datetime):
        return value.isoformat(" ")
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "item") and not isinstance(value, (bytes, bytearray, memoryview, str)):
        try:
            return value.item()  # numpy scalars
        except (AttributeError, ValueError, TypeError):
            return value
    return value


def _params(params: Any) -> Any:
    if isinstance(params, dict):
        return {k: _adapt(v) for k, v in params.items()}
    return tuple(_adapt(v) for v in (params or ()))


_POOLS: dict[str, Any] = {}
_POOL_LOCK = threading.Lock()


def _conninfo() -> str:
    url = config.DATABASE_URL.strip()
    if "sslmode=" not in url:  # never talk to the database without encryption
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


def _configure(conn) -> None:
    from psycopg.types.numeric import FloatLoader

    conn.adapters.register_loader("numeric", FloatLoader)  # AVG/SUM come back as float, like SQLite


def _check(conn) -> None:
    """Ping a pooled connection only if it sat idle for a while (Neon sleeps idle databases after 5 minutes)."""
    t = time.monotonic()
    if t - getattr(conn, "_tm_last_used", 0.0) > 20:
        ConnectionPool.check_connection(conn)
    conn._tm_last_used = t


def _pool():
    info = _conninfo()
    pool = _POOLS.get(info)
    if pool is None:
        with _POOL_LOCK:
            pool = _POOLS.get(info)
            if pool is None:
                if psycopg is None:
                    raise RuntimeError("DATABASE_URL is set but the 'psycopg' package is missing from requirements.txt")
                pool = ConnectionPool(
                    info, min_size=1, max_size=6, open=True, timeout=30,
                    kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 15,
                            "application_name": "telemed-portal"},
                    configure=_configure, check=_check, name="telemed",
                )
                _POOLS[info] = pool
    return pool


@atexit.register
def _close_pools() -> None:
    for pool in list(_POOLS.values()):
        try:
            pool.close(timeout=2)
        except Exception:
            pass


class _PgCursor:
    def __init__(self, cur, lastrowid: int | None = None):
        self._cur, self.lastrowid = cur, lastrowid
        self.rowcount = cur.rowcount

    def fetchone(self):
        return self._cur.fetchone() if self._cur.description else None

    def fetchall(self):
        return self._cur.fetchall() if self._cur.description else []

    @property
    def description(self):
        return self._cur.description


class _PgConn:
    """Gives a psycopg connection the small sqlite3-style API the app uses."""

    def __init__(self, conn):
        self.raw = conn

    def execute(self, sql: str, params: Any = ()) -> _PgCursor:
        params = crypto.seal_params(sql, _params(params))
        q = _pg_sql(sql)
        want_id = False
        m = re.match(r"\s*INSERT\s+INTO\s+(\w+)", sql, re.I)
        if m and m.group(1).lower() not in _NO_ID_TABLES and "RETURNING" not in sql.upper():
            q += " RETURNING id"
            want_id = True
        cur = self.raw.cursor()
        cur.execute(q, params)
        lastrowid = None
        if want_id:
            row = cur.fetchone()
            lastrowid = int(row["id"]) if row else None
        return _PgCursor(cur, lastrowid)

    def executemany(self, sql: str, rows: Iterable[Iterable[Any]]) -> None:
        rows = [crypto.seal_params(sql, _params(r)) for r in rows]
        if rows:
            with self.raw.cursor() as cur:
                cur.executemany(_pg_sql(sql), rows)


class _SqliteConn:
    """Thin sqlite3 wrapper so writes are encrypted the same way as on Postgres."""

    def __init__(self, conn: sqlite3.Connection):
        self.raw = conn

    def execute(self, sql: str, params: Any = ()):
        return self.raw.execute(sql, crypto.seal_params(sql, _params(params)))

    def executemany(self, sql: str, rows: Iterable[Iterable[Any]]):
        return self.raw.executemany(sql, [crypto.seal_params(sql, _params(r)) for r in rows])

    def executescript(self, script: str):
        return self.raw.executescript(script)


# ── Connections ─────────────────────────────────────────────────────────────
def connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextlib.contextmanager
def get_conn() -> Iterator[Any]:
    """One transaction: committed when the block ends, rolled back on any error."""
    if backend() == "postgres":
        with _pool().connection() as conn:  # the pool commits / rolls back for us
            yield _PgConn(conn)
        return
    conn = connect()
    try:
        yield _SqliteConn(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _first(row) -> Any:
    if row is None:
        return None
    return row[0] if isinstance(row, (sqlite3.Row, tuple, list)) else next(iter(row.values()), None)


def query(sql: str, params: Iterable[Any] = ()) -> list[dict]:
    with get_conn() as conn:
        return [crypto.open_row(dict(r)) for r in conn.execute(sql, _params(params)).fetchall()]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(sql, _params(params)).fetchone()
        return crypto.open_row(dict(row)) if row else None


def scalar(sql: str, params: Iterable[Any] = (), default: Any = 0) -> Any:
    with get_conn() as conn:
        value = _first(conn.execute(sql, _params(params)).fetchone())
        return default if value is None else crypto.open_value(value)


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    """Run a write statement and return the new row id (for INSERTs)."""
    with get_conn() as conn:
        cur = conn.execute(sql, _params(params))
        return int(cur.lastrowid or 0)


def executemany(sql: str, rows: Iterable[Iterable[Any]]) -> None:
    with get_conn() as conn:
        conn.executemany(sql, [_params(r) for r in rows])


def frame(sql: str, params: Iterable[Any] = ()) -> pd.DataFrame:
    if backend() == "postgres":
        with get_conn() as conn:
            cur = conn.execute(sql, params)
            cols = [d.name for d in (cur.description or [])]
            rows = [tuple(r.values()) for r in cur.fetchall()]
        df = pd.DataFrame.from_records(rows, columns=cols, coerce_float=True)
    else:
        with get_conn() as conn:
            df = pd.read_sql_query(sql, conn.raw, params=_params(params))
    return crypto.open_frame(df)


# ── Meta values (small key/value store) ─────────────────────────────────────
def get_meta(key: str) -> str | None:
    row = query_one("SELECT value FROM app_meta WHERE key=?", (key,))
    return row["value"] if row else None


def set_meta(key: str, value: str) -> None:
    execute("INSERT INTO app_meta (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value))


# ── Start-up ────────────────────────────────────────────────────────────────
_NEW_COLUMNS = {
    "users": [("totp_secret", "TEXT"), ("totp_enabled", "INTEGER NOT NULL DEFAULT 0"), ("backup_codes", "TEXT")],
    "audit_log": [("prev_hash", "TEXT"), ("row_hash", "TEXT")],
}


def _migrate() -> None:
    """Add columns introduced in later versions to an existing database. Safe to run every start-up."""
    for table, cols in _NEW_COLUMNS.items():
        with get_conn() as conn:
            have = _table_columns(conn, table)
            for name, decl in cols:
                if name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")


def init_db() -> None:
    """Create tables; load demo data (demo mode) or lock demo accounts (live mode); create the admin from Secrets;
    encrypt any health data still stored as plain text."""
    from core_seed import disable_demo_accounts, ensure_admin, seed_demo

    if backend() == "postgres":
        with get_conn() as conn:
            conn.raw.execute("SELECT pg_advisory_xact_lock(4242)")  # one app instance sets up at a time
            for stmt in _pg_schema().split(";"):
                if stmt.strip():
                    conn.raw.execute(stmt)
    else:
        with get_conn() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
    _migrate()
    if config.DEMO_MODE:
        if scalar("SELECT COUNT(*) FROM users") == 0:
            seed_demo()
    else:
        disable_demo_accounts()
    ensure_admin()
    if crypto.enabled():
        crypto.encrypt_existing()
    from core_twofactor import maybe_reset_all

    maybe_reset_all()


# ── Backup & restore ────────────────────────────────────────────────────────
# Parent tables first, so a restore never breaks a foreign key.
TABLE_ORDER = [
    "users", "patient_profiles", "doctor_profiles", "availability", "appointments", "consultations",
    "prescriptions", "prescription_items", "vitals", "records", "messages", "reviews", "invoices",
    "notifications", "audit_log", "app_meta",
]


def export_backup() -> bytes:
    """Every table as JSON inside a zip. Encrypted fields stay encrypted, so the file is useless without DATA_KEY."""
    import base64
    import io
    import json
    import zipfile

    from core_timeutil import stamp

    buf = io.BytesIO()
    counts = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        with get_conn() as conn:
            for table in TABLE_ORDER:
                rows = []
                for r in conn.execute(f"SELECT * FROM {table}").fetchall():
                    row = {}
                    for k, v in dict(r).items():
                        if isinstance(v, memoryview):
                            v = bytes(v)
                        row[k] = {"$b64": base64.b64encode(v).decode()} if isinstance(v, (bytes, bytearray)) else v
                    rows.append(row)
                counts[table] = len(rows)
                zf.writestr(f"{table}.json", json.dumps(rows, ensure_ascii=False))
        zf.writestr("manifest.json", json.dumps({
            "app": config.APP_NAME, "format": 1, "created_at": stamp(), "backend": backend(),
            "encrypted_fields": crypto.enabled(), "key_fingerprint": crypto.fingerprint(), "rows": counts,
        }, indent=2))
    return buf.getvalue()


def backup_manifest(data: bytes) -> dict:
    import io
    import json
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return json.loads(zf.read("manifest.json"))


def _table_columns(conn, table: str) -> set[str]:
    """Real column names of a table, used to reject unexpected keys from an uploaded backup."""
    if backend() == "postgres":
        rows = conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name=?", (table,)).fetchall()
        return {r["column_name"] for r in rows}
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows}


def restore_backup(data: bytes) -> dict:
    """Replace ALL data with the backup's contents (one transaction: all or nothing)."""
    import base64
    import io
    import json
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        if manifest.get("format") != 1:
            raise ValueError("This file is not a backup from this portal.")
        tables = {t: json.loads(zf.read(f"{t}.json")) for t in TABLE_ORDER if f"{t}.json" in zf.namelist()}
    with get_conn() as conn:
        for table in reversed(TABLE_ORDER):
            conn.execute(f"DELETE FROM {table}")
        for table in TABLE_ORDER:
            rows = tables.get(table, [])
            if not rows:
                continue
            known = _table_columns(conn, table)
            cols = [c for c in rows[0].keys() if c in known]  # ignore anything not a real column
            if not cols:
                raise ValueError(f"Backup file has no valid columns for '{table}'.")
            sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
            conn.executemany(sql, [
                tuple(base64.b64decode(v["$b64"]) if isinstance(v, dict) and "$b64" in v else v
                      for v in (row.get(c) for c in cols))
                for row in rows
            ])
        if backend() == "postgres":  # new rows must continue after the restored ids
            for table in TABLE_ORDER:
                if table not in _NO_ID_TABLES:
                    conn.raw.execute(
                        f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)")
    if crypto.enabled() and not get_meta("data_key_fingerprint"):
        set_meta("data_key_fingerprint", crypto.fingerprint())
    from core_seed import ensure_admin

    ensure_admin()  # the administrator from Secrets can always sign in afterwards
    return manifest.get("rows", {})
