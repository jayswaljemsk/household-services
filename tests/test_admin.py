"""Approvals, services and packages, search and the public catalogue."""

import pytest
from conftest import PDF, text_of, upload

from household.extensions import db
from household.models import Approval, Package, Service
from household.services import accounts, catalogue, lifecycle

SERVICE = {
    "name": "Painting",
    "description": "Walls and ceilings, painted neatly",
    "visit_name": "Touch-up visit",
    "visit_description": "Small marks painted over",
    "includes": "Floors covered",
    "base_price": 800,
    "duration_minutes": 240,
    "icon": "brush",
}


@pytest.fixture
def admin(world):
    return world.sign_in(world.admin())


def test_a_professional_is_approved_after_the_document_check(world, admin):
    person = world.professional(approval=Approval.PENDING)
    assert person.full_name in admin.get("/admin/").text
    admin.post(f"/admin/professionals/{person.id}/approve")
    db.session.refresh(person)
    assert person.is_approved


def test_no_document_means_no_approval(world, admin):
    person = world.professional(approval=Approval.PENDING, document=False)
    admin.post(f"/admin/professionals/{person.id}/approve")
    db.session.refresh(person)
    assert person.approval == Approval.PENDING


def test_a_rejected_professional_can_send_a_new_document(world, admin):
    person = world.professional(approval=Approval.PENDING)
    url = f"/admin/professionals/{person.id}/reject"
    admin.post(url, data={"reason": ""})
    db.session.refresh(person)
    assert person.approval == Approval.PENDING

    admin.post(url, data={"reason": "The scan is blurred"})
    client = world.sign_in(person)
    assert "The scan is blurred" in client.get("/professional/").text

    client.post("/profile/document", data={"document": upload(PDF + b"clearer")})
    db.session.refresh(person)
    assert person.approval == Approval.PENDING
    assert person.document.data.endswith(b"clearer")


def test_an_approved_professional_cannot_swap_the_document(world):
    person = world.professional()
    world.sign_in(person).post("/profile/document", data={"document": upload(PDF + b"other")})
    db.session.refresh(person)
    assert person.document.data == PDF
    assert person.is_approved


def test_the_admin_cannot_be_blocked(world, admin):
    boss = accounts.find_by_email("boss@example.com")
    admin.post(f"/admin/users/{boss.id}/block", data={"reason": "just testing"})
    db.session.refresh(boss)
    assert not boss.is_blocked


def test_services_can_be_added_changed_and_deleted(world, admin):
    admin.post("/admin/services/new", data=SERVICE)
    service = db.session.query(Service).filter_by(name="Painting").one()
    admin.post(f"/admin/services/{service.id}", data={**SERVICE, "base_price": 950})
    db.session.refresh(service)
    assert service.base_price == 950
    admin.post(f"/admin/services/{service.id}/delete")
    assert db.session.query(Service).filter_by(name="Painting").count() == 0


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"name": "plumbing"}, "already exists"),
        ({"name": ""}, "required"),
        ({"base_price": 0}, "between 1 and 100000"),
        ({"base_price": "free"}, "Not a valid integer"),
        ({"duration_minutes": 5}, "between 10 and 1440"),
        ({"icon": "../../x"}, "Not a valid choice"),
    ],
)
def test_service_form_checks_each_field(world, admin, changes, message):
    response = admin.post("/admin/services/new", data={**SERVICE, **changes})
    assert message in text_of(response)
    assert db.session.query(Service).count() == 2


def test_a_service_in_use_is_hidden_instead_of_deleted(client, world, admin):
    request = world.request(world.customer())
    admin.post(f"/admin/services/{world.plumbing.id}/delete")
    assert not db.session.get(Service, world.plumbing.id).is_active
    assert client.get(f"/services/{world.plumbing.id}").status_code == 404
    assert world.reload(request).service.name == "Plumbing"
    admin.post(f"/admin/services/{world.plumbing.id}/restore")
    assert client.get(f"/services/{world.plumbing.id}").status_code == 200


def test_packages_can_be_added_changed_and_deleted(world, admin):
    data = {"name": "New tap", "description": "One tap fitted", "price": 300}
    data["duration_minutes"] = 30
    admin.post(f"/admin/services/{world.plumbing.id}/packages/new", data=data)
    package = db.session.query(Package).filter_by(name="New tap").one()
    admin.post(f"/admin/packages/{package.id}", data={**data, "price": 350})
    db.session.refresh(package)
    assert package.price == 350
    admin.post(f"/admin/packages/{package.id}/delete")
    assert db.session.query(Package).filter_by(name="New tap").count() == 0


@pytest.mark.parametrize(
    ("kind", "text", "found"),
    [
        ("professionals", "ravi", "Ravi"),
        ("professionals", "plumb", "Ravi"),
        ("customers", "600036", "Asha"),
        ("requests", "asha", "Plumbing visit"),
        ("services", "clean", "Home cleaning"),
    ],
)
def test_admin_search(world, admin, kind, text, found):
    world.professional()
    world.request(world.customer())
    assert found in admin.get(f"/admin/{kind}", query_string={"q": text}).text
    assert found not in admin.get(f"/admin/{kind}", query_string={"q": "zzz"}).text


def test_low_ratings_are_pointed_out(world, admin):
    customer = world.customer()
    for name, rating in (("ravi", 2), ("sunil", 5)):
        job = world.closed(customer, world.professional(name))
        lifecycle.save_review(job, customer, rating, "")
    assert admin.get("/admin/professionals").text.count("Low rating") == 1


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


def test_what_people_write_is_shown_as_text(world):
    customer = world.customer()
    customer.full_name = "<script>alert(1)</script>"
    request = world.request(customer)
    page = world.sign_in(world.professional()).get(f"/professional/requests/{request.id}").text
    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;" in page
