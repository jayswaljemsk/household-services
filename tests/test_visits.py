"""The day of the visit, changes of plan, and the messages people get about them."""

from datetime import timedelta

import pytest

from household.clock import today
from household.errors import InvalidInput, NotFound, ServiceError
from household.extensions import db
from household.models import Notification, Status
from household.services import lifecycle, reports


@pytest.fixture
def visit(world):
    """A confirmed visit, today."""
    customer, professional = world.customer(), world.professional()
    request = world.assigned(customer, professional)
    world.move_to_today(request)
    return request


def messages_for(person):
    rows = db.session.query(Notification).filter_by(user_id=person.user_id)
    return [n.message for n in rows.order_by(Notification.id)]


def test_a_job_starts_with_the_customers_code(world, visit):
    worker = world.sign_in(visit.professional)
    url = f"/professional/requests/{visit.id}/start"
    wrong = "0000" if visit.start_code != "0000" else "1111"
    for code in (wrong, "", "12"):
        worker.post(url, data={"code": code})
        assert world.reload(visit).started_at is None
    worker.post(url, data={"code": visit.start_code})
    visit = world.reload(visit)
    assert visit.started_at is not None
    assert visit.stage == "In progress"


def test_only_the_customer_sees_the_code(world, visit):
    visit.start_code = "7316"
    db.session.commit()
    customer = world.sign_in(visit.customer).get(f"/customer/requests/{visit.id}").text
    worker = world.sign_in(visit.professional)
    assert "7316" in customer
    assert "7316" not in worker.get(f"/professional/requests/{visit.id}").text
    assert "7316" not in worker.get(f"/api/v1/requests/{visit.id}").text


def test_a_job_cannot_start_early(world):
    request = world.assigned(world.customer(), world.professional())
    with pytest.raises(ServiceError, match="before the day"):
        lifecycle.start(request, request.professional, request.start_code)


def test_the_professional_starts_before_closing(world, visit):
    with pytest.raises(ServiceError, match="code first"):
        lifecycle.close(visit, visit.professional.user)
    lifecycle.start(visit, visit.professional, visit.start_code)
    lifecycle.close(visit, visit.professional.user)
    assert visit.status == Status.CLOSED


def test_plans_are_fixed_once_the_work_starts(world, visit):
    customer, professional = visit.customer, visit.professional
    lifecycle.start(visit, professional, visit.start_code)
    tomorrow = today() + timedelta(days=1)
    for change in (
        lambda: lifecycle.cancel(visit, customer),
        lambda: lifecycle.release(visit, professional, "Feeling unwell"),
        lambda: lifecycle.reschedule(visit, customer, tomorrow, "evening"),
        lambda: lifecycle.start(visit, professional, visit.start_code),
    ):
        with pytest.raises(ServiceError):
            change()
    assert world.reload(visit).status == Status.ASSIGNED


def test_a_professional_can_give_a_job_back(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    customer = world.customer()
    request = world.assigned(customer, ravi)
    client = world.sign_in(ravi)
    client.post(f"/professional/requests/{request.id}/release", data={"reason": "Bike broke down"})
    request = world.reload(request)
    assert (request.status, request.professional_id) == (Status.REQUESTED, None)
    assert request.start_code is None
    assert "can no longer come" in messages_for(customer)[-1]
    assert "Bike broke down" in world.sign_in(customer).get(f"/customer/requests/{request.id}").text
    # It does not come back to the one who gave it away, but others can take it.
    assert client.get(f"/professional/requests/{request.id}").status_code == 404
    lifecycle.accept(request, sunil)


def test_only_the_assigned_professional_can_start_or_give_back(world, visit):
    other = world.professional("sunil")
    with pytest.raises(NotFound):
        lifecycle.start(visit, other, visit.start_code)
    with pytest.raises(NotFound):
        lifecycle.release(visit, other, "Not mine")


def test_a_visit_moves_only_to_a_time_when_the_professional_is_free(world):
    customer, ravi = world.customer("asha"), world.professional()
    request = world.assigned(customer, ravi)
    world.assigned(world.customer("bela"), ravi, days=3)
    client = world.sign_in(customer)
    url = f"/customer/requests/{request.id}/reschedule"
    busy = (today() + timedelta(days=3)).isoformat()
    client.post(url, data={"scheduled_date": busy, "slot": "morning"})
    assert world.reload(request).scheduled_date == today() + timedelta(days=2)
    client.post(url, data={"scheduled_date": busy, "slot": "evening"})
    request = world.reload(request)
    assert (request.scheduled_date.isoformat(), request.slot) == (busy, "evening")
    assert request.status == Status.ASSIGNED
    assert "moved Plumbing visit" in messages_for(ravi)[-1]


def test_moving_keeps_the_same_slot_possible(world):
    request = world.assigned(world.customer(), world.professional())
    lifecycle.reschedule(request, request.customer, request.scheduled_date, request.slot)
    with pytest.raises(InvalidInput):
        lifecycle.reschedule(request, request.customer, today() - timedelta(days=1), "morning")


def test_both_sides_hear_about_each_step(world):
    customer, ravi = world.customer(), world.professional()
    request = world.book(customer)
    lifecycle.accept(request, ravi)
    world.move_to_today(request)
    lifecycle.start(request, ravi, request.start_code)
    lifecycle.close(request, ravi.user)
    lifecycle.save_review(request, customer, 5, "")
    lifecycle.pay(request, customer, "4242424242424242")
    heard = " | ".join(messages_for(customer))
    for words in ("Ravi will come", "Ravi started work", "marked Plumbing visit as done"):
        assert words in heard
    heard = " | ".join(messages_for(ravi))
    for words in ("Asha needs someone", "gave you 5 out of 5", "paid ₹250"):
        assert words in heard


def test_new_requests_are_only_announced_nearby(world):
    near, far = world.professional("ravi"), world.professional("sunil", pin_code="560001")
    world.book(world.customer())
    assert len(messages_for(near)) == 1
    assert messages_for(far) == []


def test_notifications_belong_to_one_person(world):
    customer, ravi = world.customer(), world.professional()
    request = world.book(customer)
    note = db.session.query(Notification).filter_by(user_id=ravi.user_id).one()
    stranger, worker = world.sign_in(customer), world.sign_in(ravi)
    assert stranger.post(f"/notifications/{note.id}/open").status_code == 404
    response = worker.post(f"/notifications/{note.id}/open")
    assert response.location == f"/professional/requests/{request.id}"
    db.session.refresh(note)
    assert note.is_read


def test_opening_old_news_does_not_lead_to_a_missing_page(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.book(world.customer())
    lifecycle.accept(request, sunil)
    note = db.session.query(Notification).filter_by(user_id=ravi.user_id).one()
    assert world.sign_in(ravi).post(f"/notifications/{note.id}/open").location == "/professional/"


def test_mark_all_as_read(world):
    ravi = world.professional()
    world.book(world.customer())
    client = world.sign_in(ravi)
    assert "Mark all as read" in client.get("/notifications").text
    client.post("/notifications/read")
    assert "Mark all as read" not in client.get("/notifications").text


def test_today_page_leads_with_todays_work(world, visit):
    ravi = visit.professional
    clash = world.request(world.customer("bela"), days=0)
    page = world.sign_in(ravi).get("/professional/").text
    assert f'id="code-{visit.id}"' in page
    assert "You have another job at that time" in page
    assert f"/professional/requests/{clash.id}/accept" not in page


def test_earnings_count_only_what_is_paid(world):
    customer, ravi = world.customer(), world.professional()
    lifecycle.pay(world.closed(customer, ravi), customer, "4242424242424242")
    world.closed(customer, ravi, slot="evening")
    assert reports.earnings(ravi) == {"total": 250, "month": 250, "unpaid": 250}
    weeks = world.sign_in(ravi).get("/api/v1/summary").json["earned_by_week"]["values"]
    assert (sum(weeks), weeks[-1]) == (250, 250)
