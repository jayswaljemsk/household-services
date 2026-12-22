"""Numbers for the summary pages. Every figure comes from the database."""

from sqlalchemy import func, select

from ..extensions import db
from ..models import (
    Approval,
    Professional,
    Review,
    Role,
    ServiceRequest,
    Status,
    User,
)


def count(model, *conditions) -> int:
    return db.session.scalar(select(func.count()).select_from(model).where(*conditions))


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
