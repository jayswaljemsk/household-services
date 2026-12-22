"""What customers see on their home, bookings and booking pages."""

from conftest import text_of

from household.models import Status
from household.services import lifecycle


def test_home_shows_the_next_visit_and_what_needs_attention(world):
    customer, ravi = world.customer(), world.professional()
    done = world.closed(customer, ravi)
    request = world.assigned(customer, ravi)
    late = world.request(customer, days=-1)
    declined = world.request(customer, professional=ravi, slot="evening")
    lifecycle.reject(declined, ravi)
    text = text_of(world.sign_in(customer).get("/customer/"))
    assert request.start_code in text
    assert "Pay ₹250 and leave a review" in text
    assert "The day has passed. Pick a new time" in text
    assert "Declined. Offer it to someone else" in text
    assert "Book again" in text
    assert (done.status, late.stage) == (Status.CLOSED, "Needs a new time")


def test_a_new_customer_is_shown_where_to_start(world):
    page = world.sign_in(world.customer()).get("/customer/").text
    assert "No visits planned" in page
    assert "Book again" not in page


def test_bookings_are_split_into_upcoming_done_and_cancelled(world):
    customer, ravi = world.customer(), world.professional()
    world.closed(customer, ravi)
    lifecycle.cancel(world.request(customer), customer)
    client = world.sign_in(customer)
    assert "Nothing planned" in client.get("/customer/bookings").text
    assert "Done" in text_of(client.get("/customer/bookings?show=done"))
    assert "Plumbing visit" in client.get("/customer/bookings?show=cancelled").text
    assert client.get("/customer/bookings?show=nonsense").status_code == 200


def test_the_booking_page_says_when_nobody_works_nearby(world):
    world.professional(pin_code="560001")
    client = world.sign_in(world.customer())
    page = client.get(f"/customer/book/{world.plumbing.id}").text
    assert "data-nobody>" in page  # shown, not hidden
    world.professional("sunil")
    assert "data-nobody hidden>" in client.get(f"/customer/book/{world.plumbing.id}").text


def test_the_price_beside_each_job_is_the_price_charged(world):
    customer = world.customer()
    world.professional()
    page = text_of(world.sign_in(customer).get(f"/customer/book/{world.plumbing.id}"))
    assert "₹250" in page
    assert "₹900" in page
