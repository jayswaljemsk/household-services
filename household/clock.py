"""Time helpers. Moments are stored as UTC and shown in Indian Standard Time."""

from datetime import UTC, date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def to_ist(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC).astimezone(IST)


def now() -> datetime:
    """The time on a clock in India."""
    return datetime.now(IST)


def today() -> date:
    return now().date()
