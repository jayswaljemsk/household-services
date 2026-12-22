"""Pages anyone can open."""

from string import ascii_uppercase

from flask import Blueprint, render_template, request
from sqlalchemy import select

from ..extensions import db
from ..models import Review
from ..services import catalogue

bp = Blueprint("public", __name__)


def read_search() -> tuple[str, str, str | None]:
    """The search text, the PIN code, and a message if the PIN code is not usable."""
    text = request.args.get("q", "").strip()[:80]
    pin_code = request.args.get("pin", "").strip()
    if pin_code and not (len(pin_code) == 6 and pin_code.isascii() and pin_code.isdigit()):
        return text, "", "Enter a 6-digit PIN code. Showing every area for now."
    return text, pin_code, None


@bp.get("/")
def home():
    services = catalogue.search_services()
    by_letter = {letter: [] for letter in ascii_uppercase}
    for service in services:
        by_letter.setdefault(service.name[0].upper(), []).append(service)
    return render_template("catalogue/home.html", by_letter=by_letter, services=services)


@bp.get("/services")
def services():
    text, pin_code, problem = read_search()
    return render_template(
        "catalogue/services.html",
        services=catalogue.search_services(text, pin_code),
        q=text,
        pin=pin_code,
        problem=problem,
    )


@bp.get("/services/<int:service_id>")
def service(service_id):
    _, pin_code, _ = read_search()
    return render_template(
        "catalogue/service.html",
        service=catalogue.get_service(service_id),
        professionals=catalogue.professionals_for(service_id, pin_code),
        pin=pin_code,
    )


@bp.get("/professionals/<int:professional_id>")
def professional(professional_id):
    found = catalogue.get_available_professional(professional_id)
    reviews = db.session.scalars(
        select(Review)
        .where(Review.professional_id == professional_id)
        .order_by(Review.created_at.desc())
        .limit(20)
    ).all()
    return render_template("catalogue/professional.html", rated=found, reviews=reviews)
