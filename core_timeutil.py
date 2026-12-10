"""Time helpers. All timestamps are stored as naive local strings in TIMEZONE."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from core_config import TIMEZONE

DT_FMT = "%Y-%m-%d %H:%M"
TS_FMT = "%Y-%m-%d %H:%M:%S"
_TZ = ZoneInfo(TIMEZONE)


def now() -> datetime:
    return datetime.now(_TZ).replace(tzinfo=None, microsecond=0)


def today() -> date:
    return now().date()


def stamp() -> str:
    return now().strftime(TS_FMT)


def parse(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    for fmt in (TS_FMT, DT_FMT, "%Y-%m-%d"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    return None


def to_db(dt: datetime) -> str:
    return dt.strftime(DT_FMT)


def nice_dt(value) -> str:
    dt = parse(value)
    if not dt:
        return "—"
    d = dt.date()
    t = dt.strftime("%I:%M %p").lstrip("0")
    if d == today():
        return f"Today, {t}"
    if d == today() + timedelta(days=1):
        return f"Tomorrow, {t}"
    if d == today() - timedelta(days=1):
        return f"Yesterday, {t}"
    return f"{dt.strftime('%a, %d %b %Y')} · {t}"


def nice_date(value) -> str:
    dt = parse(value)
    return dt.strftime("%d %b %Y") if dt else "—"


def relative(value) -> str:
    """Human friendly distance from now, e.g. 'in 2 h' or '3 d ago'."""
    dt = parse(value)
    if not dt:
        return ""
    delta = dt - now()
    secs = int(delta.total_seconds())
    future = secs > 0
    secs = abs(secs)
    if secs < 60:
        txt = "now"
        return txt
    if secs < 3600:
        txt = f"{secs // 60} min"
    elif secs < 86400:
        txt = f"{secs // 3600} h {secs % 3600 // 60} min"
    else:
        txt = f"{secs // 86400} d"
    return f"in {txt}" if future else f"{txt} ago"


def age_from_dob(dob: str | None) -> int | None:
    d = parse(dob)
    if not d:
        return None
    t = today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))


def greeting() -> str:
    h = now().hour
    if h < 12:
        return "Good morning"
    if h < 17:
        return "Good afternoon"
    return "Good evening"
