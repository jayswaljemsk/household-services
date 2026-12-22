"""The list of messages behind the bell."""

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..services import lifecycle, notifications
from ..web import home_url

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@bp.get("")
@login_required
def index():
    return render_template("notifications.html", messages=notifications.latest(current_user))


@bp.post("/<int:notification_id>/open")
@login_required
def open_one(notification_id):
    found = notifications.open_one(notification_id, current_user)
    if found.request_id and lifecycle.can_see(found.request_id, current_user):
        return redirect(url_for(f"{current_user.role}.request_detail", request_id=found.request_id))
    return redirect(home_url())


@bp.post("/read")
@login_required
def mark_all_read():
    notifications.mark_all_read(current_user)
    return redirect(url_for("notifications.index"))
