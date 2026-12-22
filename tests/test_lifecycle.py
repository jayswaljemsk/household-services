"""A service request from booking to payment."""

from datetime import datetime, time, timedelta

import pytest
from conftest import text_of
from sqlalchemy import update

from household.clock import today
from household.errors import InvalidInput, NotFound, ServiceError
from household.extensions import db
from household.models import Approval, ServiceRequest, Status
from household.services import accounts, availability, lifecycle

CARD = {
    "card_name": "Asha",
    "card_number": "4242 4242 4242 4242",
    "expiry": "12/40",
    "cvv": "123",
}


def booking(**changes):
    return {
        "package_id": 0,
        "professional_id": 0,
        "scheduled_date": (today() + timedelta(days=2)).isoformat(),
        "slot": "evening",
        "address": "1 Asha Street",
        "city": "Chennai",
        "pin_code": "600036",
        "notes": "Please call first",
        **changes,
    }


def test_the_whole_journey_through_the_pages(world):
    customer, professional = world.customer(), world.professional()
    buyer, worker = world.sign_in(customer), world.sign_in(professional)
    package = world.plumbing.packages[0]

    created = buyer.post(f"/customer/book/{world.plumbing.id}", data=booking(package_id=package.id))
    page = created.location.split("?")[0]
    request = customer.requests[0]
    assert (request.status, request.price) == (Status.REQUESTED, package.price)
    assert "Plumbing plus" in worker.get("/professional/").text

    worker.post(f"/professional/requests/{request.id}/accept")
    assert world.reload(request).status == Status.ASSIGNED
    assert professional.phone in buyer.get(page).text

    world.move_to_today(request)
    buyer.post(f"{page}/close")
    request = world.reload(request)
    assert request.status == Status.CLOSED
    assert request.date_of_completion is not None

    buyer.post(f"{page}/review", data={"rating": 4, "remarks": "Neat work"})
    buyer.post(f"{page}/pay", data=CARD)
    request = world.reload(request)
    assert (request.review.rating, request.review.professional_id) == (4, professional.id)
    assert (request.payment.amount, request.payment.card_last4) == (package.price, "4242")
    assert "Neat work" in worker.get(f"/professional/requests/{request.id}").text
    assert [e.message.split(" ", 1)[1] for e in request.events] == [
        "sent the request to any Plumbing professional",
        "accepted the job",
        "closed the job",
        "rated the job 4 out of 5",
        "paid ₹900",
    ]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"scheduled_date": (today() - timedelta(days=1)).isoformat()}, "today or a later date"),
        ({"scheduled_date": (today() + timedelta(days=14)).isoformat()}, "14 days ahead"),
        ({"scheduled_date": ""}, "required"),
        ({"slot": "midnight"}, "Not a valid choice"),
        ({"pin_code": "abc"}, "6-digit"),
        ({"package_id": 999}, "Not a valid choice"),
        ({"professional_id": 999}, "Not a valid choice"),
        ({"notes": "x" * 501}, "longer than 500"),
    ],
)
def test_booking_checks_each_field(world, changes, message):
    customer = world.customer()
    world.professional()
    response = world.sign_in(customer).post(
        f"/customer/book/{world.plumbing.id}", data=booking(**changes)
    )
    assert message in text_of(response)
    assert customer.requests == []


def test_a_package_from_another_service_is_refused(world):
    world.professional()
    with pytest.raises(InvalidInput, match="package"):
        world.book(world.customer(), package=world.cleaning.packages[0])


@pytest.mark.parametrize("problem", ["pending", "blocked", "other service", "far away"])
def test_only_available_professionals_can_be_asked_for(world, problem):
    world.professional("sunil")  # someone else could come, but was not asked for
    professional = world.professional(
        service=world.cleaning if problem == "other service" else world.plumbing,
        approval=Approval.PENDING if problem == "pending" else Approval.APPROVED,
        pin_code="560001" if problem == "far away" else "600020",
    )
    if problem == "blocked":
        accounts.block(professional.user, "Poor reviews", by=world.admin())
    with pytest.raises(InvalidInput, match="in your area"):
        world.book(world.customer(), professional=professional)


def test_nobody_can_book_where_nobody_works(world):
    world.professional(pin_code="560001")
    with pytest.raises(InvalidInput, match="Nobody offers Plumbing near 600036"):
        world.book(world.customer())


def test_professionals_only_see_requests_from_their_district(world):
    here, there = world.professional("ravi"), world.professional("sunil", pin_code="560001")
    request = world.request(world.customer(pin_code="600036"))
    assert "Plumbing visit" in world.sign_in(here).get("/professional/").text
    assert "Plumbing visit" not in world.sign_in(there).get("/professional/").text
    with pytest.raises(NotFound):
        lifecycle.accept(request, there)


def test_a_professional_cannot_be_in_two_places(world):
    ravi = world.professional()
    world.assigned(world.customer("asha"), ravi)
    second = world.request(world.customer("bela"))
    with pytest.raises(ServiceError, match="already have a job"):
        lifecycle.accept(second, ravi)
    with pytest.raises(InvalidInput, match="Ravi is not free"):
        world.book(world.customer("chitra"), professional=ravi)
    lifecycle.accept(world.request(world.customer("dev"), slot="evening"), ravi)


def test_a_slot_is_open_while_someone_is_free(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    day = today() + timedelta(days=2)
    world.assigned(world.customer("asha"), ravi)
    assert availability.is_open([ravi, sunil], day, "morning")
    assert not availability.is_open([ravi], day, "morning")
    world.assigned(world.customer("bela"), sunil)
    assert not availability.is_open([ravi, sunil], day, "morning")


def test_days_off_cannot_be_booked(world):
    ravi = world.professional()
    day = today() + timedelta(days=2)
    ravi.working_days = "".join("0" if n == day.weekday() else "1" for n in range(7))
    db.session.commit()
    with pytest.raises(InvalidInput, match="not free"):
        world.book(world.customer(), day=day)
    world.book(world.customer("bela"), day=day + timedelta(days=1))


@pytest.mark.parametrize(("hour", "left"), [(7, 3), (9, 2), (13, 1), (16, 0), (22, 0)])
def test_slots_that_have_started_are_gone(world, monkeypatch, hour, left):
    ravi = world.professional()
    clock = datetime.combine(today(), time(hour))
    monkeypatch.setattr(availability, "now", lambda: clock)
    assert len(availability.open_slots([ravi])[today()]) == left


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


def test_rejecting_an_open_request_leaves_it_for_others(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.request(world.customer())
    client = world.sign_in(ravi)
    client.post(f"/professional/requests/{request.id}/reject")
    assert "Nothing is waiting" in client.get("/professional/").text
    assert world.reload(request).status == Status.REQUESTED
    lifecycle.accept(request, sunil)


def test_a_request_by_name_can_be_rejected_then_offered_to_everyone(world):
    customer = world.customer()
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.request(customer, professional=ravi)
    lifecycle.reject(request, ravi)
    assert request.status == Status.REJECTED

    world.sign_in(customer).post(f"/customer/requests/{request.id}/reopen")
    request = world.reload(request)
    assert (request.status, request.professional_id) == (Status.REQUESTED, None)
    lifecycle.accept(request, sunil)


def test_details_can_be_changed_only_before_someone_accepts(world):
    customer, professional = world.customer(), world.professional()
    request = world.request(customer)
    client = world.sign_in(customer)
    url = f"/customer/requests/{request.id}/edit"
    client.post(url, data=booking(notes="Now the sink too"))
    assert world.reload(request).notes == "Now the sink too"

    lifecycle.accept(request, professional)
    client.post(url, data=booking(notes="Too late"))
    assert world.reload(request).notes == "Now the sink too"


def test_a_job_whose_date_has_passed_cannot_be_accepted(world):
    request = world.request(world.customer(), days=-1)
    with pytest.raises(ServiceError, match="date has passed"):
        lifecycle.accept(request, world.professional())


def test_a_job_cannot_be_closed_before_the_visit(world):
    customer = world.customer()
    request = world.assigned(customer, world.professional())
    with pytest.raises(ServiceError, match="before the day"):
        lifecycle.close(request, customer.user)
    world.move_to_today(request)
    lifecycle.close(request, customer.user)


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


def test_either_side_can_close_the_job(world):
    customer, professional = world.customer(), world.professional()
    request = world.assigned(customer, professional)
    world.move_to_today(request)
    lifecycle.start(request, professional, request.start_code)
    world.sign_in(professional).post(f"/professional/requests/{request.id}/close")
    assert world.reload(request).status == Status.CLOSED


def test_a_review_can_be_updated_but_not_doubled(world):
    customer = world.customer()
    request = world.closed(customer, world.professional())
    lifecycle.save_review(request, customer, 2, "Late")
    lifecycle.save_review(request, customer, 4, "Came back and fixed it")
    request = world.reload(request)
    assert (request.review.rating, request.review.remarks) == (4, "Came back and fixed it")


@pytest.mark.parametrize("rating", ["0", "6", "", "five"])
def test_ratings_run_from_one_to_five(world, rating):
    customer = world.customer()
    request = world.closed(customer, world.professional())
    response = world.sign_in(customer).post(
        f"/customer/requests/{request.id}/review", data={"rating": rating}
    )
    assert response.status_code == 400
    assert world.reload(request).review is None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"card_number": "4111 1111 1111 1111"}, "never a real card"),
        ({"card_number": "4000 0000 0000 0002"}, "declined"),
        ({"card_number": "1234"}, "16 digits"),
        ({"expiry": "01/20"}, "expired"),
        ({"expiry": "13/40"}, "Use MM/YY"),
        ({"cvv": "12"}, "3 digits"),
    ],
)
def test_payment_checks_the_card(world, changes, message):
    customer = world.customer()
    request = world.closed(customer, world.professional())
    response = world.sign_in(customer).post(
        f"/customer/requests/{request.id}/pay", data={**CARD, **changes}
    )
    assert message in response.text
    assert world.reload(request).payment is None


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


def test_blocking_a_professional_frees_their_jobs(world):
    customer, ravi = world.customer(), world.professional("ravi")
    active, done = world.assigned(customer, ravi), world.closed(customer, ravi, slot="evening")
    accounts.block(ravi.user, "Poor reviews", by=world.admin())
    active, done = world.reload(active), world.reload(done)
    assert (active.status, active.professional_id) == (Status.REQUESTED, None)
    assert (done.status, done.professional_id) == (Status.CLOSED, ravi.id)


def test_blocking_a_customer_cancels_their_open_requests(world):
    customer = world.customer()
    request = world.request(customer)
    accounts.block(customer.user, "Fake bookings", by=world.admin())
    assert world.reload(request).status == Status.CANCELLED
