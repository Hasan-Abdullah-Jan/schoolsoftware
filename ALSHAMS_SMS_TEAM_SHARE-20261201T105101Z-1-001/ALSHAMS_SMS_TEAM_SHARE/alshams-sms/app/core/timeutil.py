"""Timestamps such as FeePayment.paid_at are stored by SQLite's CURRENT_TIMESTAMP, which is UTC
with no time-zone marker. Printing them as-is showed receipts 5 hours behind Pakistan time.
Always convert with these helpers before showing a time to a person."""
from datetime import datetime, timezone


def to_local(dt: datetime | None) -> datetime | None:
    """UTC (naive or aware) -> this computer's local time, time-zone aware."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()


def local_str(dt: datetime | None, fmt: str = "%d-%b-%Y %I:%M %p") -> str:
    loc = to_local(dt)
    return loc.strftime(fmt) if loc else ""


def local_date(dt: datetime | None):
    loc = to_local(dt)
    return loc.date() if loc else None
