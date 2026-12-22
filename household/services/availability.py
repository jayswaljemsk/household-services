"""Who covers which area, and when they are free.

An Indian PIN code starts with three digits for its postal district. A professional takes
jobs in their own district, on their working days, one job for each time slot.
"""

from datetime import date, timedelta

from sqlalchemy import select

from ..clock import now, today
from ..extensions import db
from ..models import SLOT_STARTS, Approval, Professional, ServiceRequest, Slot, Status, User

BOOKING_DAYS = 14


def district(pin_code: str) -> str:
    return pin_code[:3]


def in_district(column, pin_code: str):
    """SQL condition: this PIN code column is in the same district."""
    return column.startswith(district(pin_code), autoescape=True)


def can_take_jobs():
    """SQL condition: approved and not blocked."""
    return (Professional.approval == Approval.APPROVED) & Professional.user.has(
        User.is_blocked.is_(False)
    )


def covering(service_id: int, pin_code: str) -> list[Professional]:
    return list(
        db.session.scalars(
            select(Professional).where(
                Professional.service_id == service_id,
                can_take_jobs(),
                in_district(Professional.pin_code, pin_code),
            )
        )
    )


def has_started(day: date, slot: str) -> bool:
    """True once it is too late to book this slot."""
    moment = now()
    return day < moment.date() or (day == moment.date() and moment.hour >= SLOT_STARTS[Slot(slot)])


def _taken(professional_ids: list[int], ignore: int | None = None) -> set[tuple[int, date, str]]:
    rows = db.session.execute(
        select(
            ServiceRequest.professional_id, ServiceRequest.scheduled_date, ServiceRequest.slot
        ).where(
            ServiceRequest.professional_id.in_(professional_ids),
            ServiceRequest.status == Status.ASSIGNED,
            ServiceRequest.scheduled_date >= today(),
            ServiceRequest.id != (ignore or 0),
        )
    )
    return {tuple(row) for row in rows}


def open_slots(
    professionals: list[Professional], *, ignore: int | None = None
) -> dict[date, list[str]]:
    """For each day that can be booked, the slots when at least one of these people is free."""
    taken = _taken([p.id for p in professionals], ignore)
    days = [today() + timedelta(days=n) for n in range(BOOKING_DAYS)]
    return {
        day: [
            slot.value
            for slot in Slot
            if not has_started(day, slot)
            and any(p.works_on(day) and (p.id, day, slot.value) not in taken for p in professionals)
        ]
        for day in days
    }


def is_open(
    professionals: list[Professional], day: date, slot: str, *, ignore: int | None = None
) -> bool:
    return slot in open_slots(professionals, ignore=ignore).get(day, [])


def timetable(professionals: list[Professional], *, ignore: int | None = None) -> dict:
    """Free times as plain data for the booking page: "0" is anyone, then each person by id."""

    def as_text(people: list[Professional]) -> dict[str, list[str]]:
        return {day.isoformat(): slots for day, slots in open_slots(people, ignore=ignore).items()}

    return {"0": as_text(professionals), **{str(p.id): as_text([p]) for p in professionals}}
