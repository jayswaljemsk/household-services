"""Short messages for one person, shown behind the bell."""

from sqlalchemy import func, select, update

from ..errors import NotFound
from ..extensions import db
from ..models import Notification, ServiceRequest, User


def notify(user: User, message: str, request: ServiceRequest | None = None) -> None:
    """Add a message. The caller commits, so it is saved together with what it is about."""
    db.session.add(
        Notification(user_id=user.id, message=message, request_id=request.id if request else None)
    )


def unread_count(user: User) -> int:
    return db.session.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id, Notification.is_read.is_(False)
        )
    )


def latest(user: User, limit: int = 50) -> list[Notification]:
    return list(
        db.session.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.id.desc())
            .limit(limit)
        )
    )


def open_one(notification_id: int, user: User) -> Notification:
    found = db.session.get(Notification, notification_id)
    if not found or found.user_id != user.id:
        raise NotFound
    found.is_read = True
    db.session.commit()
    return found


def mark_all_read(user: User) -> None:
    db.session.execute(
        update(Notification).where(Notification.user_id == user.id).values(is_read=True)
    )
    db.session.commit()
