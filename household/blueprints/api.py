"""A small JSON API. It uses the same login, rules and services as the pages."""

from flask import Blueprint, jsonify, request, url_for
from flask_login import current_user
from sqlalchemy import select
from werkzeug.datastructures import MultiDict

from ..errors import InvalidInput
from ..extensions import db
from ..forms import RequestDetailsForm
from ..models import ServiceRequest, Status
from ..services import availability, catalogue, lifecycle, reports
from .public import read_search

bp = Blueprint("api", __name__, url_prefix="/api/v1")

PER_PAGE = 20


@bp.before_request
def require_sign_in():
    public = {"api.services", "api.service", "api.professionals", "api.free_times"}
    if request.endpoint not in public and not current_user.is_authenticated:
        return jsonify(error="Sign in first."), 401
    return None


def _service_json(service, *, with_packages=False) -> dict:
    body = {
        "id": service.id,
        "name": service.name,
        "description": service.description,
        "base_price": service.base_price,
        "duration_minutes": service.duration_minutes,
    }
    if with_packages:
        body["packages"] = [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "price": p.price,
                "duration_minutes": p.duration_minutes,
            }
            for p in service.active_packages
        ]
    return body


def _request_json(found: ServiceRequest) -> dict:
    body = {
        "id": found.id,
        "service": found.service.name,
        "package": found.package.name if found.package else None,
        "status": found.status,
        "scheduled_date": found.scheduled_date.isoformat(),
        "slot": found.slot,
        "city": found.city,
        "pin_code": found.pin_code,
        "price": found.price,
        "notes": found.notes,
        "professional": found.professional.full_name if found.professional else None,
        "date_of_request": found.date_of_request.isoformat() + "Z",
        "date_of_completion": (
            found.date_of_completion.isoformat() + "Z" if found.date_of_completion else None
        ),
        "rating": found.review.rating if found.review else None,
        "is_paid": found.payment is not None,
    }
    if current_user.is_customer or lifecycle.shows_contact_details(found, current_user):
        body["address"] = found.address
    return body


@bp.get("/services")
def services():
    text, pin_code, problem = read_search()
    if problem:
        raise InvalidInput("pin must be 6 digits.")
    return jsonify(services=[_service_json(s) for s in catalogue.search_services(text, pin_code)])


@bp.get("/services/<int:service_id>")
def service(service_id):
    return jsonify(_service_json(catalogue.get_service(service_id), with_packages=True))


@bp.get("/professionals")
def professionals():
    _, pin_code, problem = read_search()
    if problem:
        raise InvalidInput("pin must be 6 digits.")
    rows = catalogue.professionals_for(request.args.get("service_id", type=int), pin_code)
    return jsonify(
        professionals=[
            {
                "id": r.professional.id,
                "name": r.professional.full_name,
                "service_id": r.professional.service_id,
                "city": r.professional.city,
                "experience_years": r.professional.experience_years,
                "rating": r.rating,
                "review_count": r.review_count,
            }
            for r in rows
        ]
    )


@bp.get("/availability")
def free_times():
    """Who offers a service near a PIN code, and when they are free in the next two weeks."""
    _, pin_code, problem = read_search()
    service_id = request.args.get("service_id", type=int)
    if problem or not pin_code or not service_id:
        raise InvalidInput("Send service_id and a 6-digit pin.")
    catalogue.get_service(service_id)
    rows = catalogue.professionals_for(service_id, pin_code)
    return jsonify(
        professionals=[
            {"id": r.professional.id, "name": r.professional.full_name, "rating": r.rating}
            for r in rows
        ],
        times=availability.timetable([r.professional for r in rows]),
    )


@bp.get("/requests")
def requests():
    query = select(ServiceRequest).where(lifecycle.visible_to(current_user))
    status = request.args.get("status", "")
    if status:
        if status not in set(Status):
            raise InvalidInput(f"status must be one of: {', '.join(Status)}.")
        query = query.where(ServiceRequest.status == status)
    page = db.paginate(
        query.order_by(ServiceRequest.id.desc()), per_page=PER_PAGE, max_per_page=PER_PAGE
    )
    return jsonify(
        requests=[_request_json(r) for r in page.items],
        page=page.page,
        pages=page.pages,
        total=page.total,
    )


@bp.get("/requests/<int:request_id>")
def request_detail(request_id):
    return jsonify(_request_json(lifecycle.get_visible(request_id, current_user)))


@bp.post("/requests")
def create_request():
    """Book a service. Send the X-CSRFToken header, as this uses the login cookie."""
    if not current_user.is_customer:
        return jsonify(error="Only customers can book a service."), 403
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise InvalidInput("Send a JSON object.")
    ids = {name: body.get(name) for name in ("service_id", "package_id", "professional_id")}
    for name, value in ids.items():
        is_id = isinstance(value, int) and not isinstance(value, bool)
        if not is_id and (value is not None or name == "service_id"):
            raise InvalidInput(f"{name} must be a whole number.")

    customer = current_user.customer
    defaults = {"address": customer.address, "city": customer.city, "pin_code": customer.pin_code}
    text_fields = {
        name: str(value)
        for name, value in {**defaults, **body}.items()
        if name in RequestDetailsForm.__dict__ and value is not None
    }
    form = RequestDetailsForm(formdata=MultiDict(text_fields), meta={"csrf": False})
    if not form.validate():
        return jsonify(error="Some fields need fixing.", fields=form.errors), 400
    created = lifecycle.create(customer, **ids, **form.details())
    response = jsonify(_request_json(created))
    response.headers["Location"] = url_for("api.request_detail", request_id=created.id)
    return response, 201


@bp.get("/summary")
def summary():
    return jsonify(reports.summary_for(current_user))
