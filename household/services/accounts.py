"""Registration, sign-in, profiles and the admin's decisions about people."""

import hashlib
import hmac
from datetime import timedelta

from flask import current_app
from sqlalchemy import delete, func, select
from werkzeug.security import check_password_hash, generate_password_hash

from ..clock import utcnow
from ..errors import InvalidInput, ServiceError
from ..extensions import db
from ..models import (
    Approval,
    Customer,
    Document,
    LoginAttempt,
    Professional,
    Role,
    Service,
    User,
)
from . import lifecycle
from .documents import CheckedFile
from .notifications import notify

MAX_FAILED_LOGINS = 8
LOGIN_WINDOW = timedelta(minutes=15)
DEMO_DOMAIN = "@demo.example"

# Compared against when the email is unknown, so both cases take the same time.
_UNUSED_HASH = generate_password_hash("no account uses this")


def normalise_email(email: str) -> str:
    return email.strip().lower()


def find_by_email(email: str) -> User | None:
    return db.session.scalar(select(User).where(User.email == normalise_email(email)))


def _attempt_key(email: str, address: str) -> str:
    secret = current_app.config["SECRET_KEY"].encode()
    return hmac.new(
        secret, f"{normalise_email(email)}|{address}".encode(), hashlib.sha256
    ).hexdigest()


def sign_in(email: str, password: str, address: str) -> User:
    """Return the user, or raise with a message that does not reveal which part was wrong."""
    key = _attempt_key(email, address)
    since = utcnow() - LOGIN_WINDOW
    failures = db.session.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.key == key, LoginAttempt.created_at > since
        )
    )
    if failures >= MAX_FAILED_LOGINS:
        raise ServiceError("Too many failed attempts. Wait 15 minutes, then try again.")

    user = find_by_email(email)
    if not check_password_hash(user.password_hash if user else _UNUSED_HASH, password) or not user:
        db.session.execute(delete(LoginAttempt).where(LoginAttempt.created_at <= since))
        db.session.add(LoginAttempt(key=key))
        db.session.commit()
        raise InvalidInput("The email or password is not right.")

    if user.is_blocked:
        raise ServiceError(f"This account is blocked. Reason: {user.blocked_reason}")

    db.session.execute(delete(LoginAttempt).where(LoginAttempt.key == key))
    db.session.commit()
    return user


def _new_user(email: str, password: str, role: Role) -> User:
    if find_by_email(email):
        raise InvalidInput("An account with this email already exists. Sign in instead.")
    user = User(
        email=normalise_email(email), password_hash=generate_password_hash(password), role=role
    )
    db.session.add(user)
    return user


def register_customer(*, email: str, password: str, **details) -> User:
    user = _new_user(email, password, Role.CUSTOMER)
    user.customer = Customer(**details)
    db.session.commit()
    return user


def register_professional(
    *, email: str, password: str, service_id: int, document: CheckedFile, **details
) -> User:
    service = db.session.get(Service, service_id)
    if not service or not service.is_active:
        raise InvalidInput("Choose a service from the list.")
    user = _new_user(email, password, Role.PROFESSIONAL)
    user.professional = Professional(service=service, **details)
    user.professional.document = Document(**document.as_columns())
    db.session.commit()
    return user


def save_admin(email: str, password: str) -> User:
    """Create the admin, or set a new password on the existing one."""
    user = find_by_email(email)
    if user and not user.is_admin:
        raise InvalidInput("That email belongs to a customer or professional.")
    if user:
        user.password_hash = generate_password_hash(password)
        user.session_version += 1
    else:
        user = _new_user(email, password, Role.ADMIN)
    db.session.commit()
    return user


def is_protected(user: User) -> bool:
    """Shared demo accounts must keep working for the next visitor."""
    return current_app.config["DEMO_MODE"] and user.email.endswith(DEMO_DOMAIN)


def change_password(user: User, current: str, new: str) -> None:
    if is_protected(user):
        raise ServiceError("The shared demo accounts keep their password.")
    if not check_password_hash(user.password_hash, current):
        raise InvalidInput("Your current password is not right.")
    user.password_hash = generate_password_hash(new)
    user.session_version += 1
    db.session.commit()


def update_profile(user: User, **details) -> None:
    for field, value in details.items():
        setattr(user.profile, field, value)
    db.session.commit()


def replace_document(professional: Professional, document: CheckedFile) -> None:
    """A new document always goes back to the admin for a fresh check."""
    if professional.is_approved:
        raise ServiceError("Your documents are already approved.")
    if professional.document:
        for column, value in document.as_columns().items():
            setattr(professional.document, column, value)
        professional.document.uploaded_at = utcnow()
    else:
        professional.document = Document(**document.as_columns())
    professional.approval = Approval.PENDING
    professional.approval_note = None
    db.session.commit()


def review_professional(professional: Professional, *, approve: bool, note: str = "") -> None:
    if professional.approval != Approval.PENDING:
        raise ServiceError(f"{professional.full_name} has already been reviewed.")
    if approve and not professional.document:
        raise ServiceError("There is no document to check yet, so this cannot be approved.")
    if not approve and not note:
        raise InvalidInput("Say what is wrong, so the professional can fix it.")
    professional.approval = Approval.APPROVED if approve else Approval.REJECTED
    professional.approval_note = note or None
    professional.reviewed_at = utcnow()
    result = (
        "Your documents are approved. You can take jobs now"
        if approve
        else f"Your documents need another look: {note}"
    )
    notify(professional.user, result)
    db.session.commit()


def block(user: User, reason: str, *, by: User) -> None:
    """Block a user, sign them out, and release any work that depends on them."""
    if user.is_admin:
        raise ServiceError("An admin account cannot be blocked.")
    if is_protected(user):
        raise ServiceError("The shared demo accounts cannot be blocked.")
    if user.is_blocked:
        raise ServiceError(f"{user.display_name} is already blocked.")
    user.is_blocked = True
    user.blocked_reason = reason
    user.session_version += 1
    if user.professional:
        lifecycle.release_professional(user.professional, by=by)
    else:
        lifecycle.cancel_all_for_customer(user.customer, by=by)
    db.session.commit()


def unblock(user: User) -> None:
    if not user.is_blocked:
        raise ServiceError(f"{user.display_name} is not blocked.")
    user.is_blocked = False
    user.blocked_reason = None
    db.session.commit()
