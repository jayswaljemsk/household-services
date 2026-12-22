"""Pages anyone can open."""

from flask import Blueprint, render_template, request, session
from flask_login import current_user

from ..services import availability, catalogue, reports

bp = Blueprint("public", __name__)


def read_search() -> tuple[str, str, str | None]:
    """The search text, the PIN code, and a message if the PIN code is not usable."""
    text = request.args.get("q", "").strip()[:80]
    pin_code = request.args.get("pin", "").strip()
    if pin_code and not (len(pin_code) == 6 and pin_code.isascii() and pin_code.isdigit()):
        return text, "", "Enter a 6-digit PIN code. Showing every area for now."
    return text, pin_code, None


def _area() -> str:
    """The PIN code to show results for: the one just typed, or the one we already know."""
    _, pin_code, _ = read_search()
    if "pin" in request.args:
        session["pin"] = pin_code
    elif "pin" not in session and current_user.is_authenticated and current_user.is_customer:
        return current_user.customer.pin_code
    return session.get("pin", "")


@bp.get("/")
def home():
    best = [
        (row, catalogue.reviews_with_words(1, professional_id=row.professional.id))
        for row in [r for r in catalogue.professionals_for() if r.review_count > 1][:4]
    ]
    return render_template(
        "catalogue/home.html",
        services=catalogue.search_services(),
        popular=catalogue.popular_jobs(5),
        best=best,
        pin=_area(),
    )


@bp.get("/services")
def services():
    text, _, problem = read_search()
    pin_code = _area()
    return render_template(
        "catalogue/services.html",
        services=catalogue.search_services(text, pin_code),
        q=text,
        pin=pin_code,
        problem=problem,
    )


@bp.get("/services/<int:service_id>")
def service(service_id):
    pin_code = _area()
    return render_template(
        "catalogue/service.html",
        service=catalogue.get_service(service_id),
        professionals=catalogue.professionals_for(service_id, pin_code),
        rating=catalogue.rating_of_service(service_id),
        reviews=catalogue.reviews_with_words(4, service_id=service_id),
        pin=pin_code,
    )


@bp.get("/professionals/<int:professional_id>")
def professional(professional_id):
    found = catalogue.get_available_professional(professional_id)
    person = found.professional
    free = ((day, slots[0]) for day, slots in availability.open_slots([person]).items() if slots)
    return render_template(
        "catalogue/professional.html",
        rated=found,
        reviews=catalogue.reviews_with_words(20, professional_id=professional_id),
        jobs_done=reports.jobs_done(person),
        next_free=next(free, None),
    )
