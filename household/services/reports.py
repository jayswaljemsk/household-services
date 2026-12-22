"""Numbers for the summary pages. Every figure comes from the database."""

from datetime import timedelta

from sqlalchemy import func, select

from ..clock import to_ist, today
from ..extensions import db
from ..models import (
    Approval,
    Payment,
    Professional,
    Review,
    Role,
    Service,
    ServiceRequest,
    Status,
    User,
)
from .lifecycle import visible_to

WEEKS_SHOWN = 8


def count(model, *conditions) -> int:
    return db.session.scalar(select(func.count()).select_from(model).where(*conditions))


def _requests_by_status(scope) -> dict:
    found = dict(
        db.session.execute(
            select(ServiceRequest.status, func.count()).where(scope).group_by(ServiceRequest.status)
        ).all()
    )
    return {
        "labels": [status.value.capitalize() for status in Status],
        "values": [found.get(status.value, 0) for status in Status],
    }


def _ratings(*conditions) -> dict:
    found = dict(
        db.session.execute(
            select(Review.rating, func.count()).where(*conditions).group_by(Review.rating)
        ).all()
    )
    stars = [5, 4, 3, 2, 1]
    return {
        "labels": [f"{n} star" if n == 1 else f"{n} stars" for n in stars],
        "values": [found.get(n, 0) for n in stars],
    }


def _paid_by_service(scope) -> dict:
    rows = db.session.execute(
        select(Service.name, func.sum(Payment.amount))
        .join(ServiceRequest, ServiceRequest.service_id == Service.id)
        .join(Payment, Payment.request_id == ServiceRequest.id)
        .where(scope)
        .group_by(Service.name)
        .order_by(func.sum(Payment.amount).desc())
    ).all()
    return {"labels": [name for name, _ in rows], "values": [int(total) for _, total in rows]}


def _requests_by_week(scope) -> dict:
    this_week = today() - timedelta(days=today().weekday())
    weeks = [this_week - timedelta(weeks=n) for n in reversed(range(WEEKS_SHOWN))]
    totals = dict.fromkeys(weeks, 0)
    for moment in db.session.scalars(select(ServiceRequest.date_of_request).where(scope)):
        day = to_ist(moment).date()
        week = day - timedelta(days=day.weekday())
        if week in totals:
            totals[week] += 1
    return {
        "labels": [f"{week.day} {week:%b}" for week in weeks],
        "values": list(totals.values()),
    }


def summary_for(user: User) -> dict:
    """The charts on this user's summary page, limited to what they are allowed to see."""
    if user.is_professional:
        # Only their own jobs: open requests are not theirs yet.
        scope = ServiceRequest.professional_id == user.professional.id
        return {
            "requests_by_status": _requests_by_status(scope),
            "ratings": _ratings(Review.professional_id == user.professional.id),
        }
    scope = visible_to(user)
    if user.is_customer:
        return {
            "requests_by_status": _requests_by_status(scope),
            "paid_by_service": _paid_by_service(scope),
        }
    return {
        "requests_by_status": _requests_by_status(scope),
        "ratings": _ratings(),
        "requests_by_week": _requests_by_week(scope),
        "paid_by_service": _paid_by_service(scope),
    }


def admin_counts() -> dict:
    return {
        "waiting": count(Professional, Professional.approval == Approval.PENDING),
        "professionals": count(Professional, Professional.approval == Approval.APPROVED),
        "customers": count(User, User.role == Role.CUSTOMER),
        "open": count(
            ServiceRequest, ServiceRequest.status.in_([Status.REQUESTED, Status.ASSIGNED])
        ),
        "blocked": count(User, User.is_blocked.is_(True)),
    }


def rating_of(professional: Professional) -> tuple[float | None, int]:
    average, number = db.session.execute(
        select(func.avg(Review.rating), func.count(Review.id)).where(
            Review.professional_id == professional.id
        )
    ).one()
    return (round(float(average), 1) if average else None), number


def jobs_done(professional: Professional) -> int:
    return count(
        ServiceRequest,
        ServiceRequest.professional_id == professional.id,
        ServiceRequest.status == Status.CLOSED,
    )
