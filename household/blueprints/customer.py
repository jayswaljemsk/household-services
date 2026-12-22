"""Pages for customers: book, change, cancel, close, review and pay."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from wtforms import SelectChoice

from ..access import customer_required
from ..clock import today
from ..errors import NotFound, ServiceError
from ..extensions import db
from ..forms import BookingForm, PaymentForm, RequestDetailsForm, RescheduleForm, ReviewForm
from ..models import ServiceRequest, Status
from ..services import availability, catalogue, lifecycle
from ..web import attempt, go_back

bp = Blueprint("customer", __name__, url_prefix="/customer")

PER_PAGE = 10


def _own_request(request_id: int) -> ServiceRequest:
    return lifecycle.get_visible(request_id, current_user)


def _request_url(request_id: int) -> str:
    return url_for("customer.request_detail", request_id=request_id)


def _bookings(*conditions):
    return select(ServiceRequest).where(
        ServiceRequest.customer_id == current_user.customer.id, *conditions
    )


@bp.get("/")
@customer_required
def home():
    soonest = (ServiceRequest.scheduled_date, ServiceRequest.id)
    visits = db.session.scalars(
        _bookings(ServiceRequest.status == Status.ASSIGNED).order_by(*soonest)
    ).all()
    waiting = db.session.scalars(
        _bookings(ServiceRequest.status == Status.REQUESTED).order_by(*soonest)
    ).all()
    declined = db.session.scalars(_bookings(ServiceRequest.status == Status.REJECTED)).all()
    done = db.session.scalars(
        _bookings(ServiceRequest.status == Status.CLOSED).order_by(
            ServiceRequest.date_of_completion.desc()
        )
    ).all()
    return render_template(
        "customer/home.html",
        next_visit=visits[0] if visits else None,
        later=visits[1:] + [r for r in waiting if r.scheduled_date >= today()],
        to_do=declined
        + [r for r in waiting if r.scheduled_date < today()]
        + [r for r in done if not r.payment or not r.review],
        again=[r for r in done if r.professional.is_approved and r.service.is_active][:3],
        services=catalogue.search_services(),
    )


BOOKING_TABS = {
    "upcoming": (Status.REQUESTED, Status.ASSIGNED, Status.REJECTED),
    "done": (Status.CLOSED,),
    "cancelled": (Status.CANCELLED,),
}


@bp.get("/bookings")
@customer_required
def bookings():
    tab = request.args.get("show", "upcoming")
    if tab not in BOOKING_TABS:
        tab = "upcoming"
    newest_first = ServiceRequest.scheduled_date.desc()
    order = ServiceRequest.scheduled_date if tab == "upcoming" else newest_first
    page = db.paginate(
        _bookings(ServiceRequest.status.in_(BOOKING_TABS[tab])).order_by(order, ServiceRequest.id),
        per_page=PER_PAGE,
        max_per_page=PER_PAGE,
    )
    return render_template("customer/bookings.html", page=page, tab=tab, tabs=BOOKING_TABS)


@bp.route("/book/<int:service_id>", methods=["GET", "POST"])
@customer_required
def book(service_id):
    service = catalogue.get_service(service_id)
    customer = current_user.customer
    form = BookingForm(
        address=customer.address,
        city=customer.city,
        pin_code=customer.pin_code,
        package_id=request.args.get("package", 0, type=int),
        professional_id=request.args.get("professional", 0, type=int),
    )
    pin_code = form.pin_code.data or ""
    rated = catalogue.professionals_for(service.id, pin_code)
    form.package_id.choices = [SelectChoice(0, service.visit_name)] + [
        SelectChoice(p.id, p.name) for p in service.active_packages
    ]
    form.professional_id.choices = [SelectChoice(0, ANYONE)] + [
        SelectChoice(r.professional.id, professional_label(r)) for r in rated
    ]
    if form.validate_on_submit():
        details = form.details("package_id", "professional_id")
        try:
            created = lifecycle.create(
                customer,
                service_id=service.id,
                package_id=form.package_id.data or None,
                professional_id=form.professional_id.data or None,
                **details,
            )
        except ServiceError as error:
            flash(str(error), "danger")
        else:
            return redirect(url_for("customer.request_detail", request_id=created.id, sent=1))
    return render_template(
        "customer/book.html",
        form=form,
        service=service,
        times=availability.timetable([r.professional for r in rated]),
        someone_near=bool(rated),
    )


ANYONE = "Whoever is free"


def professional_label(rated) -> str:
    rating = f"{rated.rating} out of 5" if rated.rating else "no reviews yet"
    return f"{rated.professional.full_name}, {rating}"


@bp.get("/requests/<int:request_id>")
@customer_required
def request_detail(request_id):
    found = _own_request(request_id)
    review_form = ReviewForm(obj=found.review) if found.status == Status.CLOSED else None
    return render_template(
        "customer/request.html",
        req=found,
        review_form=review_form,
        show_contact=lifecycle.shows_contact_details(found, current_user),
        just_sent="sent" in request.args,
        visit_began=availability.has_started(found.scheduled_date, found.slot),
    )


@bp.route("/requests/<int:request_id>/edit", methods=["GET", "POST"])
@customer_required
def edit_request(request_id):
    found = _own_request(request_id)
    if found.status != Status.REQUESTED:
        flash("Only a request nobody has accepted yet can be changed.", "warning")
        return redirect(_request_url(request_id))
    form = RequestDetailsForm(obj=found)
    if form.validate_on_submit():
        attempt(
            lifecycle.edit,
            found,
            current_user.customer,
            success="Your changes are saved.",
            **form.details(),
        )
        return redirect(_request_url(request_id))
    people = availability.covering(found.service_id, found.pin_code)
    if found.professional_id:
        people = [p for p in people if p.id == found.professional_id]
    return render_template(
        "customer/edit_request.html",
        form=form,
        req=found,
        times=availability.timetable(people),
    )


@bp.route("/requests/<int:request_id>/reschedule", methods=["GET", "POST"])
@customer_required
def reschedule_request(request_id):
    found = _own_request(request_id)
    if found.status != Status.ASSIGNED or found.started_at:
        flash("Only a confirmed visit that has not started can be moved.", "warning")
        return redirect(_request_url(request_id))
    form = RescheduleForm(obj=found)
    if form.validate_on_submit() and attempt(
        lifecycle.reschedule,
        found,
        current_user.customer,
        form.scheduled_date.data,
        form.slot.data,
        success="Your visit is moved.",
    ):
        return redirect(_request_url(request_id))
    return render_template(
        "customer/reschedule.html",
        form=form,
        req=found,
        times=availability.timetable([found.professional], ignore=found.id),
    )


@bp.post("/requests/<int:request_id>/cancel")
@customer_required
def cancel_request(request_id):
    attempt(
        lifecycle.cancel,
        _own_request(request_id),
        current_user.customer,
        success="The request is cancelled.",
    )
    return go_back(_request_url(request_id))


@bp.post("/requests/<int:request_id>/reopen")
@customer_required
def reopen_request(request_id):
    attempt(
        lifecycle.reopen,
        _own_request(request_id),
        current_user.customer,
        success="Every professional in this service can now see your request.",
    )
    return redirect(_request_url(request_id))


@bp.post("/requests/<int:request_id>/close")
@customer_required
def close_request(request_id):
    attempt(
        lifecycle.close,
        _own_request(request_id),
        current_user,
        success="The job is closed. How did it go?",
    )
    return redirect(_request_url(request_id))


@bp.post("/requests/<int:request_id>/review")
@customer_required
def review_request(request_id):
    found = _own_request(request_id)
    form = ReviewForm()
    if form.validate_on_submit():
        attempt(
            lifecycle.save_review,
            found,
            current_user.customer,
            form.rating.data,
            form.remarks.data,
            success="Thank you. Your review is saved.",
        )
        return redirect(_request_url(request_id))
    return render_template(
        "customer/request.html", req=found, review_form=form, show_contact=False
    ), 400


@bp.route("/requests/<int:request_id>/pay", methods=["GET", "POST"])
@customer_required
def pay(request_id):
    found = _own_request(request_id)
    if found.status != Status.CLOSED or found.payment:
        flash("There is nothing to pay for this request.", "info")
        return redirect(_request_url(request_id))
    form = PaymentForm(card_name=current_user.customer.full_name)
    if form.validate_on_submit():
        try:
            payment = lifecycle.pay(found, current_user.customer, form.card_number.data)
        except NotFound:
            raise
        except ServiceError as error:
            form.card_number.errors = [str(error)]
        else:
            flash(f"Paid. Your reference is {payment.reference}.", "success")
            return redirect(_request_url(request_id))
    return render_template("customer/pay.html", form=form, req=found)


@bp.get("/summary")
@customer_required
def summary():
    return render_template("summary.html", heading="Your bookings in numbers")
