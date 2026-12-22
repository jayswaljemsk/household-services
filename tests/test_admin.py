"""Approvals, services and packages, search and the public catalogue."""

import pytest

from household.models import Approval
from household.services import catalogue, lifecycle


def test_search_treats_wildcards_as_plain_text(world):
    assert catalogue.search_services("%") == []
    assert catalogue.search_services("_") == []


def test_customers_search_by_name_and_pin_code(client, world):
    world.professional(pin_code="600020")
    names = [s.name for s in catalogue.search_services("", "600099")]
    assert names == ["Plumbing"]
    assert catalogue.search_services("", "110001") == []
    assert [s.name for s in catalogue.search_services("cleaning plus")] == ["Home cleaning"]
    assert "Enter a 6-digit PIN code" in client.get("/services?pin=12").text


def test_the_best_rated_professional_comes_first(world):
    customer = world.customer()
    for name, rating in (("ravi", 2), ("sunil", 5)):
        person = world.professional(name)
        lifecycle.save_review(world.closed(customer, person), customer, rating, "")
    rows = catalogue.professionals_for(world.plumbing.id)
    assert [(r.professional.full_name, r.rating) for r in rows] == [("Sunil", 5.0), ("Ravi", 2.0)]


def test_public_profiles_hide_contact_details(client, world):
    person = world.professional()
    page = client.get(f"/professionals/{person.id}").text
    assert person.phone not in page
    assert person.address not in page
    assert person.user.email not in page


@pytest.mark.parametrize("approval", [Approval.PENDING, Approval.REJECTED])
def test_unapproved_professionals_have_no_public_profile(client, world, approval):
    person = world.professional(approval=approval)
    assert client.get(f"/professionals/{person.id}").status_code == 404
