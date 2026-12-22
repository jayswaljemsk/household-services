"""Who may open a page. Whether a particular record is theirs is checked in the services."""

from .extensions import db, login_manager
from .models import User


@login_manager.user_loader
def load_user(session_id: str) -> User | None:
    user_id, _, version = session_id.partition(":")
    if not (user_id.isdigit() and version.isdigit()):
        return None
    user = db.session.get(User, int(user_id))
    if not user or user.is_blocked or user.session_version != int(version):
        return None
    return user
