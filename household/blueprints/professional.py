"""Pages for service professionals: requests to answer, jobs, search and summary."""

from datetime import date

from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select

from ..access import approved_professional_required, professional_required
from ..clock import today
from ..extensions import db
from ..forms import DocumentForm, ReasonForm, StartForm
from ..models import SLOT_STARTS, Customer, ServiceRequest, Slot, Status
from ..services import catalogue, lifecycle, reports
from ..web import attempt, flash_form_errors, go_back

bp = Blueprint("professional", __name__, url_prefix="/professional")

PER_PAGE = 10


def _jobs(*conditions):
    return select(ServiceRequest).where(
        ServiceRequest.professional_id == current_user.professional.id, *conditions
    )


@bp.get("/")
@professional_required
def home():
    professional = current_user.professional
    if not professional.is_approved:
        return render_template(
            "professional/waiting.html", professional=professional, form=DocumentForm()
        )
    waiting = db.session.scalars(
        select(ServiceRequest).where(lifecycle.open_to(professional)).limit(50)
    ).all()
    active = db.session.scalars(_jobs(ServiceRequest.status == Status.ASSIGNED)).all()
    waiting, active = sorted(waiting, key=_by_time), sorted(active, key=_by_time)
    return render_template(
        "professional/home.html",
        professional=professional,
        waiting=waiting,
        busy={(r.scheduled_date, r.slot) for r in active},
        due=[r for r in active if r.scheduled_date <= today()],
        upcoming=[r for r in active if r.scheduled_date > today()],
        earnings=reports.earnings(professional),
        rating=reports.rating_of(professional),
        start_form=StartForm(),
    )


def _by_time(job: ServiceRequest) -> tuple:
    return job.scheduled_date, SLOT_STARTS[Slot(job.slot)], job.id


@bp.get("/requests/<int:request_id>")
@professional_required
def request_detail(request_id):
    found = lifecycle.get_visible(request_id, current_user)
    return render_template(
        "professional/request.html",
        req=found,
        show_contact=lifecycle.shows_contact_details(found, current_user),
        start_form=StartForm(),
    )


@bp.post("/requests/<int:request_id>/accept")
@approved_professional_required
def accept_request(request_id):
    done = attempt(
        lifecycle.accept,
        db.get_or_404(ServiceRequest, request_id),
        current_user.professional,
        success="The job is yours. The customer's phone number and address are now shown.",
    )
    if done:
        return go_back(url_for("professional.request_detail", request_id=request_id))
    return go_back(url_for("professional.home"))


@bp.post("/requests/<int:request_id>/reject")
@approved_professional_required
def reject_request(request_id):
    attempt(
        lifecycle.reject,
        db.get_or_404(ServiceRequest, request_id),
        current_user.professional,
        success="Rejected. It is off your list.",
    )
    return go_back(url_for("professional.home"))


@bp.post("/requests/<int:request_id>/start")
@approved_professional_required
def start_request(request_id):
    found = lifecycle.get_visible(request_id, current_user)
    form = StartForm()
    if form.validate_on_submit():
        attempt(
            lifecycle.start,
            found,
            current_user.professional,
            form.code.data,
            success="The job has started. Close it when the work is done.",
        )
    else:
        flash_form_errors(form)
    return redirect(url_for("professional.request_detail", request_id=request_id))


@bp.post("/requests/<int:request_id>/release")
@approved_professional_required
def release_request(request_id):
    found = lifecycle.get_visible(request_id, current_user)
    form = ReasonForm()
    if not form.validate_on_submit():
        flash_form_errors(form)
        return redirect(url_for("professional.request_detail", request_id=request_id))
    attempt(
        lifecycle.release,
        found,
        current_user.professional,
        form.reason.data,
        success="The job is given back. The customer has been told.",
    )
    return redirect(url_for("professional.home"))


@bp.post("/requests/<int:request_id>/close")
@approved_professional_required
def close_request(request_id):
    attempt(
        lifecycle.close,
        lifecycle.get_visible(request_id, current_user),
        current_user,
        success="Well done. The customer can now pay and leave a review.",
    )
    return go_back(url_for("professional.request_detail", request_id=request_id))


@bp.get("/search")
@approved_professional_required
def search():
    text = request.args.get("q", "").strip()[:80]
    status = request.args.get("status", "")
    day_text = request.args.get("date", "")
    try:
        day = date.fromisoformat(day_text) if day_text else None
    except ValueError:
        day = None

    query = select(ServiceRequest).join(Customer).where(lifecycle.visible_to(current_user))
    if text:
        query = query.where(
            catalogue.matches(
                text, Customer.full_name, ServiceRequest.city, ServiceRequest.pin_code
            )
        )
    if status in set(Status):
        query = query.where(ServiceRequest.status == status)
    if day:
        query = query.where(ServiceRequest.scheduled_date == day)
    page = db.paginate(
        query.order_by(ServiceRequest.scheduled_date.desc(), ServiceRequest.id.desc()),
        per_page=PER_PAGE,
        max_per_page=PER_PAGE,
    )
    return render_template(
        "professional/search.html",
        page=page,
        q=text,
        status_filter=status,
        date=day.isoformat() if day else "",
    )


@bp.get("/summary")
@approved_professional_required
def summary():
    professional = current_user.professional
    return render_template(
        "professional/earnings.html",
        earnings=reports.earnings(professional),
        jobs_done=reports.jobs_done(professional),
        rating=reports.rating_of(professional),
    )
