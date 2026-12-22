"""Who can open what: between roles, and between two people with the same role."""

import pytest

from household.extensions import db
from household.models import Approval
from household.services import lifecycle

ADMIN_PAGES = [
    "/admin/",
    "/admin/services",
    "/admin/services/new",
    "/admin/professionals",
    "/admin/customers",
    "/admin/requests",
    "/admin/search",
    "/admin/summary",
]
CUSTOMER_PAGES = ["/customer/", "/customer/book/1", "/customer/summary"]
PROFESSIONAL_PAGES = ["/professional/", "/professional/search", "/professional/summary"]


@pytest.mark.parametrize("url", ADMIN_PAGES + CUSTOMER_PAGES + PROFESSIONAL_PAGES)
def test_visitors_are_sent_to_sign_in(client, world, url):
    response = client.get(url)
    assert response.status_code == 302
    assert response.location.startswith("/login?next=")


def test_each_role_only_opens_its_own_pages(world):
    clients = {
        "admin": world.sign_in(world.admin()),
        "customer": world.sign_in(world.customer()),
        "professional": world.sign_in(world.professional()),
    }
    pages = {
        "admin": ADMIN_PAGES,
        "customer": CUSTOMER_PAGES,
        "professional": PROFESSIONAL_PAGES,
    }
    for role, client in clients.items():
        for owner, urls in pages.items():
            for url in urls:
                expected = 200 if role == owner else 403
                assert client.get(url).status_code == expected, (role, url)


def test_only_the_admin_can_use_admin_actions(world):
    customer, professional = world.customer(), world.professional(approval=Approval.PENDING)
    urls = [
        f"/admin/professionals/{professional.id}/approve",
        f"/admin/users/{customer.user_id}/block",
        f"/admin/services/{world.plumbing.id}/delete",
        "/admin/services/new",
    ]
    for person in (customer, professional):
        client = world.sign_in(person)
        for url in urls:
            assert client.post(url, data={"reason": "because"}).status_code == 403
    db.session.refresh(professional)
    assert professional.approval == Approval.PENDING


def test_a_customer_cannot_touch_someone_elses_request(world):
    owner, stranger = world.customer("asha"), world.customer("bela")
    request = world.request(owner)
    client = world.sign_in(stranger)
    base = f"/customer/requests/{request.id}"
    for url in (base, f"{base}/edit", f"{base}/pay", f"/api/v1/requests/{request.id}"):
        assert client.get(url).status_code == 404
    for action in ("edit", "cancel", "close", "reopen", "review", "pay"):
        assert client.post(f"{base}/{action}", data={"rating": 1}).status_code == 404
    assert world.reload(request).status == "requested"


def test_a_professional_cannot_touch_someone_elses_job(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.assigned(world.customer(), ravi)
    client = world.sign_in(sunil)
    base = f"/professional/requests/{request.id}"
    assert client.get(base).status_code == 404
    for action in ("accept", "reject", "close"):
        assert client.post(f"{base}/{action}").status_code == 404
    assert world.reload(request).professional_id == ravi.id


def test_professionals_only_see_requests_for_their_own_service(world):
    request = world.request(world.customer(), service=world.cleaning)
    client = world.sign_in(world.professional())
    assert client.get(f"/professional/requests/{request.id}").status_code == 404
    assert client.post(f"/professional/requests/{request.id}/accept").status_code == 404


def test_a_request_for_one_professional_is_hidden_from_the_others(world):
    ravi, sunil = world.professional("ravi"), world.professional("sunil")
    request = world.request(world.customer(), professional=ravi)
    url = f"/professional/requests/{request.id}"
    assert world.sign_in(ravi).get(url).status_code == 200
    assert world.sign_in(sunil).get(url).status_code == 404


def test_unapproved_professionals_cannot_see_or_take_requests(world):
    request = world.request(world.customer())
    client = world.sign_in(world.professional(approval=Approval.PENDING))
    assert client.get(f"/professional/requests/{request.id}").status_code == 404
    assert client.post(f"/professional/requests/{request.id}/accept").location == "/professional/"
    assert world.reload(request).status == "requested"


def test_contact_details_are_shared_only_while_the_job_is_on(world):
    customer, professional = world.customer(), world.professional()
    request = world.request(customer)
    client = world.sign_in(professional)
    page, api = f"/professional/requests/{request.id}", f"/api/v1/requests/{request.id}"

    def is_shown():
        in_page = customer.phone in (text := client.get(page).text) and customer.address in text
        assert in_page == ("address" in client.get(api).json)
        return in_page

    assert not is_shown()
    lifecycle.accept(request, professional)
    assert is_shown()
    world.move_to_today(request)
    lifecycle.close(request, professional.user)
    assert not is_shown()


def test_documents_open_only_for_the_admin_and_their_owner(client, world):
    owner, other = world.professional("ravi"), world.professional("sunil")
    url = f"/documents/{owner.document.id}"
    assert client.get(url).status_code == 302
    assert world.sign_in(other).get(url).status_code == 404
    assert world.sign_in(world.customer()).get(url).status_code == 404
    for person in (owner, world.admin()):
        response = world.sign_in(person).get(url)
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Cache-Control"] == "no-store"


def test_a_blocked_user_is_signed_out_at_once(world):
    customer = world.customer()
    client = world.sign_in(customer)
    admin = world.sign_in(world.admin())
    admin.post(f"/admin/users/{customer.user_id}/block", data={"reason": "Fake bookings"})
    assert client.get("/customer/").status_code == 302
    response = client.post(
        "/login", data={"email": customer.user.email, "password": "correct horse 9"}
    )
    assert "Fake bookings" in response.text

    admin.post(f"/admin/users/{customer.user_id}/unblock")
    assert world.sign_in(customer).get("/customer/").status_code == 200


def test_changes_are_never_made_by_a_link(app):
    """Every address that only changes something must refuse GET."""
    verbs = ("delete", "restore", "block", "unblock", "approve", "accept", "reject", "cancel")
    for rule in app.url_map.iter_rules():
        if rule.rule.rsplit("/", 1)[-1] in {*verbs, "close", "reopen", "logout", "review"}:
            assert "GET" not in rule.methods, rule.rule


def test_security_headers(client, world):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert "unsafe-inline" not in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
