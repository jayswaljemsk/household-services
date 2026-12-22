"""Who can open what: between roles, and between two people with the same role."""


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
