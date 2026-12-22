"""The life of a service request.

    requested --accept--> assigned --close--> closed
    requested --reject--> rejected --reopen--> requested
    requested or assigned --cancel--> cancelled

An open request can be accepted by any approved professional in that service. A customer may
instead ask for one professional by name; only then does saying no make it `rejected`.
Every function checks that the person acting is allowed to touch this request.
"""

import secrets
from datetime import date

from sqlalchemy import and_, exists, or_, select, update

from ..clock import today, utcnow
from ..errors import InvalidInput, NotFound, ServiceError
from ..extensions import db
from ..models import (
    Customer,
    Decline,
    Package,
    Payment,
    Professional,
    RequestEvent,
    Review,
    Service,
    ServiceRequest,
    Status,
    User,
)

OPEN_STATUSES = (Status.REQUESTED, Status.ASSIGNED)
DECLINED_TEST_CARD = "4000000000000002"
TEST_CARDS = {"4242424242424242", "5555555555554444", DECLINED_TEST_CARD}


# --- Who can see what -------------------------------------------------------------------


def open_to(professional: Professional):
    """SQL condition: requests waiting for an answer from this professional."""
    declined = exists().where(
        Decline.request_id == ServiceRequest.id, Decline.professional_id == professional.id
    )
    return and_(
        ServiceRequest.status == Status.REQUESTED,
        or_(
            ServiceRequest.professional_id == professional.id,
            and_(
                ServiceRequest.professional_id.is_(None),
                ServiceRequest.service_id == professional.service_id,
                ~declined,
            ),
        ),
    )


def visible_to(user: User):
    """SQL condition: every request this user may look at."""
    if user.is_admin:
        return ServiceRequest.id.is_not(None)
    if user.is_customer:
        return ServiceRequest.customer_id == user.customer.id
    professional = user.professional
    own = ServiceRequest.professional_id == professional.id
    return or_(own, open_to(professional)) if professional.is_approved else own


def get_visible(request_id: int, user: User) -> ServiceRequest:
    request = db.session.scalar(
        select(ServiceRequest).where(ServiceRequest.id == request_id, visible_to(user))
    )
    if not request:
        raise NotFound
    return request


def shows_contact_details(request: ServiceRequest, user: User) -> bool:
    """Phone numbers and the street address are shared only while the job is on."""
    if user.is_admin:
        return True
    return request.status == Status.ASSIGNED


# --- Helpers ----------------------------------------------------------------------------


def _log(request: ServiceRequest, actor: User | None, message: str) -> None:
    db.session.add(
        RequestEvent(request_id=request.id, actor_id=actor.id if actor else None, message=message)
    )


def _move(request: ServiceRequest, *, start: tuple[Status, ...], conflict: str, **values) -> None:
    """Change a request only if it is still in one of the `start` states.

    The check and the change are one UPDATE, so when two people act at the same moment
    exactly one of them succeeds.
    """
    conditions = [ServiceRequest.id == request.id, ServiceRequest.status.in_(start)]
    if request.professional_id is None:
        conditions.append(ServiceRequest.professional_id.is_(None))
    else:
        conditions.append(ServiceRequest.professional_id == request.professional_id)
    result = db.session.execute(
        update(ServiceRequest)
        .where(*conditions)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.session.rollback()
        raise ServiceError(conflict)
    db.session.refresh(request)


def _require_owner(request: ServiceRequest, customer: Customer) -> None:
    if request.customer_id != customer.id:
        raise NotFound


def _require_can_answer(request: ServiceRequest, professional: Professional) -> None:
    if not professional.is_approved:
        raise ServiceError("Your account must be approved before you can take requests.")
    asked_directly = request.professional_id == professional.id
    open_in_trade = (
        request.professional_id is None and request.service_id == professional.service_id
    )
    if not (asked_directly or open_in_trade):
        raise NotFound


def _find_professional(professional_id: int | None, service_id: int) -> Professional | None:
    if not professional_id:
        return None
    professional = db.session.get(Professional, professional_id)
    if (
        not professional
        or professional.service_id != service_id
        or not professional.is_approved
        or professional.user.is_blocked
    ):
        raise InvalidInput("That professional is not available for this service.")
    return professional


# --- Customer actions -------------------------------------------------------------------


def create(
    customer: Customer,
    *,
    service_id: int,
    package_id: int | None,
    professional_id: int | None,
    scheduled_date: date,
    slot: str,
    address: str,
    city: str,
    pin_code: str,
    notes: str = "",
) -> ServiceRequest:
    service = db.session.get(Service, service_id)
    if not service or not service.is_active:
        raise InvalidInput("That service is not available.")
    package = db.session.get(Package, package_id) if package_id else None
    if package_id and (not package or package.service_id != service.id or not package.is_active):
        raise InvalidInput("That package is not available.")
    professional = _find_professional(professional_id, service.id)

    request = ServiceRequest(
        customer=customer,
        service=service,
        package=package,
        professional=professional,
        scheduled_date=scheduled_date,
        slot=slot,
        address=address,
        city=city,
        pin_code=pin_code,
        notes=notes,
        price=package.price if package else service.base_price,
    )
    db.session.add(request)
    db.session.flush()
    asked = f"{professional.full_name}" if professional else f"any {service.name} professional"
    _log(request, customer.user, f"{customer.full_name} sent the request to {asked}")
    db.session.commit()
    return request


def edit(request: ServiceRequest, customer: Customer, **changes) -> None:
    _require_owner(request, customer)
    _move(
        request,
        start=(Status.REQUESTED,),
        conflict="This request can no longer be changed.",
        **changes,
    )
    _log(request, customer.user, f"{customer.full_name} changed the details")
    db.session.commit()


def cancel(request: ServiceRequest, customer: Customer) -> None:
    _require_owner(request, customer)
    _move(
        request,
        start=OPEN_STATUSES,
        conflict="This request can no longer be cancelled.",
        status=Status.CANCELLED,
    )
    _log(request, customer.user, f"{customer.full_name} cancelled the request")
    db.session.commit()


def reopen(request: ServiceRequest, customer: Customer) -> None:
    """After the chosen professional says no, offer the job to everyone in that service."""
    _require_owner(request, customer)
    _move(
        request,
        start=(Status.REJECTED,),
        conflict="Only a rejected request can be sent to others.",
        status=Status.REQUESTED,
        professional_id=None,
    )
    _log(request, customer.user, f"{customer.full_name} opened the request to everyone")
    db.session.commit()


def save_review(request: ServiceRequest, customer: Customer, rating: int, remarks: str) -> None:
    _require_owner(request, customer)
    if request.status != Status.CLOSED:
        raise ServiceError("You can review a job once it is closed.")
    if request.review:
        request.review.rating = rating
        request.review.remarks = remarks
        _log(request, customer.user, f"{customer.full_name} updated the review")
    else:
        db.session.add(
            Review(
                request_id=request.id,
                professional_id=request.professional_id,
                rating=rating,
                remarks=remarks,
            )
        )
        _log(request, customer.user, f"{customer.full_name} rated the job {rating} out of 5")
    db.session.commit()


def pay(request: ServiceRequest, customer: Customer, card_number: str) -> Payment:
    """Pretend to charge a card. Real card numbers are refused, so none can be sent here."""
    _require_owner(request, customer)
    if request.status != Status.CLOSED:
        raise ServiceError("You can pay once the job is closed.")
    if request.payment:
        raise ServiceError("This job is already paid for.")
    digits = card_number.replace(" ", "")
    if digits not in TEST_CARDS:
        raise InvalidInput("Use one of the test cards shown on this page, never a real card.")
    if digits == DECLINED_TEST_CARD:
        raise InvalidInput("The card was declined. No payment was made.")
    payment = Payment(
        request_id=request.id,
        amount=request.price,
        card_last4=digits[-4:],
        reference=f"AZ-{secrets.token_hex(4).upper()}",
    )
    db.session.add(payment)
    _log(request, customer.user, f"{customer.full_name} paid ₹{request.price:,}")
    db.session.commit()
    return payment


# --- Professional actions ---------------------------------------------------------------


def accept(request: ServiceRequest, professional: Professional) -> None:
    _require_can_answer(request, professional)
    if request.scheduled_date < today():
        raise ServiceError("The date has passed. The customer needs to pick a new one.")
    _move(
        request,
        start=(Status.REQUESTED,),
        conflict="This request has already been taken or withdrawn.",
        status=Status.ASSIGNED,
        professional_id=professional.id,
    )
    _log(request, professional.user, f"{professional.full_name} accepted the job")
    db.session.commit()


def reject(request: ServiceRequest, professional: Professional) -> None:
    """Say no. A request sent to this professional by name becomes `rejected`;
    an open one only disappears from their own list."""
    _require_can_answer(request, professional)
    if request.professional_id is None:
        if request.status != Status.REQUESTED:
            raise ServiceError("This request has already been taken or withdrawn.")
        if not db.session.get(Decline, (request.id, professional.id)):
            db.session.add(Decline(request_id=request.id, professional_id=professional.id))
    else:
        _move(
            request,
            start=(Status.REQUESTED,),
            conflict="This request has already been answered.",
            status=Status.REJECTED,
        )
        _log(request, professional.user, f"{professional.full_name} could not take the job")
    db.session.commit()


# --- Either side ------------------------------------------------------------------------


def close(request: ServiceRequest, user: User) -> None:
    """The customer or the assigned professional marks the job as done."""
    is_customer = user.customer and request.customer_id == user.customer.id
    is_professional = user.professional and request.professional_id == user.professional.id
    if not (is_customer or is_professional):
        raise NotFound
    _move(
        request,
        start=(Status.ASSIGNED,),
        conflict="Only a job that is under way can be closed.",
        status=Status.CLOSED,
        date_of_completion=utcnow(),
    )
    _log(request, user, f"{user.display_name} closed the job")
    db.session.commit()


# --- When the admin blocks someone ------------------------------------------------------
# These two do not commit: they are part of the same change as the block itself.


def release_professional(professional: Professional, *, by: User) -> None:
    """Put a blocked professional's unfinished jobs back in the open list."""
    for request in db.session.scalars(
        select(ServiceRequest).where(
            ServiceRequest.professional_id == professional.id,
            ServiceRequest.status.in_(OPEN_STATUSES),
        )
    ):
        request.status = Status.REQUESTED
        request.professional_id = None
        _log(request, by, f"{professional.full_name} is no longer available, so this is open again")


def cancel_all_for_customer(customer: Customer, *, by: User) -> None:
    for request in db.session.scalars(
        select(ServiceRequest).where(
            ServiceRequest.customer_id == customer.id, ServiceRequest.status.in_(OPEN_STATUSES)
        )
    ):
        request.status = Status.CANCELLED
        _log(request, by, "Cancelled because the customer's account was blocked")
