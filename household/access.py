"""Who may open a page. Whether a particular record is theirs is checked in the services."""

from functools import wraps

from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required

from .extensions import db, login_manager
from .models import Role, User


@login_manager.user_loader
def load_user(session_id: str) -> User | None:
    user_id, _, version = session_id.partition(":")
    if not (user_id.isdigit() and version.isdigit()):
        return None
    user = db.session.get(User, int(user_id))
    if not user or user.is_blocked or user.session_version != int(version):
        return None
    return user


def role_required(role: Role):
    def decorate(view):
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorate


admin_required = role_required(Role.ADMIN)
customer_required = role_required(Role.CUSTOMER)
professional_required = role_required(Role.PROFESSIONAL)


def approved_professional_required(view):
    @wraps(view)
    @professional_required
    def wrapper(*args, **kwargs):
        if not current_user.professional.is_approved:
            flash("The admin has to approve your account first.", "warning")
            return redirect(url_for("professional.home"))
        return view(*args, **kwargs)

    return wrapper
