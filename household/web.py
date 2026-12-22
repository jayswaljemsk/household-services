"""Things every page shares: template helpers, security headers and error pages."""

from datetime import date
from urllib.parse import urlsplit

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from .clock import to_ist, today
from .errors import NotFound, ServiceError
from .extensions import db
from .models import STATUS_LABELS
from .navigation import main_links, tab_links
from .seed import DEMO_LOGINS
from .services.notifications import unread_count

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

ERROR_TEXT = {
    400: ("That did not work", "The form was out of date or incomplete. Go back and try again."),
    403: ("This page is not for your account", "Sign in with a different account to open it."),
    404: ("Page not found", "The link may be old, or the record is not yours to see."),
    413: ("That file is too big", "Choose a file smaller than 2 MB."),
    500: ("Something broke on our side", "Nothing was changed. Try again in a minute."),
}


def is_local_path(target: str | None) -> bool:
    """True only for a path on this site, so a link cannot send people elsewhere."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return False
    parts = urlsplit(target)
    return not parts.scheme and not parts.netloc


def home_url() -> str:
    if not current_user.is_authenticated:
        return url_for("public.home")
    return url_for(f"{current_user.role}.home")


def go_back(default: str):
    """Return to the page the button was on."""
    target = request.form.get("next")
    return redirect(target if is_local_path(target) else default)


def attempt(action, *args, success: str, **kwargs) -> bool:
    """Run a service action and tell the user how it went. Missing records still give a 404."""
    try:
        action(*args, **kwargs)
    except NotFound:
        raise
    except ServiceError as error:
        flash(str(error), "danger")
        return False
    flash(success, "success")
    return True


def flash_form_errors(form) -> None:
    for errors in form.errors.values():
        for error in errors:
            flash(str(error), "danger")


def _duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    parts = [f"{hours} hr" if hours else "", f"{rest} min" if rest else ""]
    return " ".join(part for part in parts if part)


def _initials(name: str) -> str:
    words = name.split()
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()


def _wants_json() -> bool:
    return request.path.startswith("/api/")


def _error_response(code: int, message: str | None = None):
    title, text = ERROR_TEXT.get(code, ERROR_TEXT[400])
    if _wants_json():
        return jsonify(error=message or title), code
    return render_template("error.html", title=title, text=message or text, code=code), code


def register(app: Flask) -> None:
    app.jinja_env.filters.update(
        rupees=lambda amount: f"₹{amount:,}",
        day=lambda value: f"{value.day} {value:%b %Y}",
        weekday=lambda value: f"{value:%a} {value.day} {value:%b}",
        moment=lambda value: f"{to_ist(value).day} {to_ist(value):%b %Y, %I:%M %p}",
        duration=_duration,
        as_date=date.fromisoformat,
    )
    app.jinja_env.globals.update(home_url=home_url)
    app.jinja_env.filters["initials"] = _initials

    @app.url_defaults
    def add_asset_version(endpoint, values):
        # Fonts are left out: the style sheet refers to them by their plain address.
        if endpoint == "static" and not values["filename"].startswith("fonts/"):
            values.setdefault("v", app.config["ASSET_VERSION"] or None)

    @app.context_processor
    def shared_values():
        return {
            "today": today(),
            "status_labels": STATUS_LABELS,
            "unread": unread_count(current_user) if current_user.is_authenticated else 0,
            "demo_mode": app.config["DEMO_MODE"],
            "demo_logins": DEMO_LOGINS,
            "main_links": main_links,
            "tab_links": tab_links,
        }

    @app.after_request
    def add_headers(response):
        headers = response.headers
        headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "same-origin"
        if app.config["PRODUCTION"]:
            headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.endpoint != "static":
            # Stops the back button from showing private pages after signing out.
            headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ServiceError)
    def service_error(error):
        db.session.rollback()
        if isinstance(error, NotFound):
            return _error_response(404)
        return _error_response(error.status_code, str(error))

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return _error_response(400)

    @app.errorhandler(HTTPException)
    def http_error(error):
        if error.code and error.code < 400:
            return error
        if error.code in ERROR_TEXT:
            return _error_response(error.code)
        return _error_response(error.code or 500, error.description)

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return _error_response(500)
