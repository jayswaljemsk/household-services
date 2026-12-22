"""Who can open what: between roles, and between two people with the same role."""

from household.models import Approval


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


def test_security_headers(client, world):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert "unsafe-inline" not in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
