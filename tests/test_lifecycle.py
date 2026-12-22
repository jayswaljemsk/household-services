"""A service request from booking to payment."""

import pytest
from sqlalchemy import update

from household.errors import InvalidInput, NotFound, ServiceError
from household.extensions import db
from household.models import ServiceRequest, Status
from household.services import lifecycle

CARD = {
    "card_name": "Asha",
    "card_number": "4242 4242 4242 4242",
    "expiry": "12/40",
    "cvv": "123",
}


def test_a_package_from_another_service_is_refused(world):
    with pytest.raises(InvalidInput):
        world.request(world.customer(), package=world.cleaning.packages[0])


def test_the_first_professional_to_accept_gets_the_job(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.request(world.customer())
    lifecycle.accept(request, ravi)
    with pytest.raises(NotFound):
        lifecycle.accept(request, sunil)
    assert world.reload(request).professional_id == ravi.id


def test_two_people_acting_at_the_same_moment(app, world):
    """Sunil's page still shows the request as open when Ravi's answer arrives first."""
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.request(world.customer())
    assert request.professional_id is None  # loaded into this session, and now out of date

    with db.engine.begin() as other_visitor:
        other_visitor.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == request.id)
            .values(status=Status.ASSIGNED, professional_id=ravi.id)
        )
    with pytest.raises(ServiceError, match="already been taken"):
        lifecycle.accept(request, sunil)
    assert world.reload(request).professional_id == ravi.id


def test_a_job_whose_date_has_passed_cannot_be_accepted(world):
    request = world.request(world.customer(), days=-1)
    with pytest.raises(ServiceError, match="date has passed"):
        lifecycle.accept(request, world.professional())


def test_moves_that_are_not_allowed(world):
    customer, professional = world.customer(), world.professional()
    waiting = world.request(customer)
    done = world.closed(customer, professional)
    cancelled = world.request(customer)
    lifecycle.cancel(cancelled, customer)

    not_allowed = [
        lambda: lifecycle.close(waiting, customer.user),
        lambda: lifecycle.reopen(waiting, customer),
        lambda: lifecycle.save_review(waiting, customer, 5, ""),
        lambda: lifecycle.pay(waiting, customer, CARD["card_number"]),
        lambda: lifecycle.cancel(done, customer),
        lambda: lifecycle.close(done, customer.user),
        lambda: lifecycle.reject(done, professional),
        lambda: lifecycle.accept(cancelled, professional),
        lambda: lifecycle.cancel(cancelled, customer),
    ]
    for move in not_allowed:
        with pytest.raises(ServiceError):
            move()
    states = [world.reload(r).status for r in (waiting, done, cancelled)]
    assert states == [Status.REQUESTED, Status.CLOSED, Status.CANCELLED]


def test_a_review_can_be_updated_but_not_doubled(world):
    customer = world.customer()
    request = world.closed(customer, world.professional())
    lifecycle.save_review(request, customer, 2, "Late")
    lifecycle.save_review(request, customer, 4, "Came back and fixed it")
    request = world.reload(request)
    assert (request.review.rating, request.review.remarks) == (4, "Came back and fixed it")


def test_a_job_is_paid_only_once(world):
    customer = world.customer()
    request = world.closed(customer, world.professional())
    lifecycle.pay(request, customer, CARD["card_number"])
    with pytest.raises(ServiceError, match="already paid"):
        lifecycle.pay(world.reload(request), customer, CARD["card_number"])


def test_the_price_does_not_change_after_booking(world):
    request = world.request(world.customer())
    world.plumbing.base_price = 9999
    db.session.commit()
    assert world.reload(request).price == 250
