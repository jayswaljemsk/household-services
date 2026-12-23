"""The demo data, the setup commands and the protections for a public demo."""

from pathlib import Path

import pytest
from conftest import PASSWORD

from household import seed
from household.extensions import db
from household.models import Professional, Service, ServiceRequest, Status, User
from household.services import accounts


@pytest.fixture
def demo(app):
    app.config["DEMO_MODE"] = True
    seed.reset_demo()
    return app


def sign_in(app, role):
    client = app.test_client()
    client.post("/login", data={"email": seed.DEMO_LOGINS[role], "password": PASSWORD})
    return client


def test_demo_data_covers_every_state(demo):
    statuses = {r.status for r in db.session.query(ServiceRequest)}
    assert statuses == set(Status)
    assert {p.approval for p in db.session.query(Professional)} == {
        "pending",
        "approved",
        "rejected",
    }


def test_every_page_opens_for_the_demo_accounts(demo):
    """Follows each link on each page, so a broken template or link cannot hide."""
    import re

    for role in seed.DEMO_LOGINS:
        client = sign_in(demo, role)
        waiting, seen = ["/", "/services?q=clean&pin=600001"], set()
        while waiting:
            url = waiting.pop()
            if url in seen:
                continue
            seen.add(url)
            response = client.get(url, follow_redirects=True)
            assert response.status_code == 200, (role, url)
            if response.mimetype == "text/html":
                links = re.findall(r'href="(/[^"#]*)', response.text)
                waiting += [link.replace("&amp;", "&") for link in links]
        assert len(seen) > 20, role


def test_demo_accounts_stay_usable(demo):
    admin = sign_in(demo, "Admin")
    user = accounts.find_by_email(seed.DEMO_LOGINS["Customer"])
    admin.post(f"/admin/users/{user.id}/block", data={"reason": "just because"})
    db.session.refresh(user)
    assert not user.is_blocked
    new = "changed it 123"
    sign_in(demo, "Customer").post(
        "/profile/password", data={"current": PASSWORD, "new": new, "repeat": new}
    )
    assert sign_in(demo, "Customer").get("/customer/").status_code == 200


def test_choosing_a_demo_account_fills_in_the_sign_in_form(demo, client):
    assert "Try a demo account" in client.get("/login").text
    for role, email in seed.DEMO_LOGINS.items():
        page = client.get("/login", query_string={"demo": role}).text
        assert f'value="{email}"' in page
        assert f'value="{PASSWORD}"' in page
        assert sign_in(demo, role).get(f"/{role.lower()}/").status_code == 200


def test_demo_accounts_are_offered_only_on_a_demo(demo, client):
    plain = client.get("/login").text
    assert PASSWORD not in plain  # nothing is filled in until someone chooses
    demo.config["DEMO_MODE"] = False
    page = client.get("/login?demo=Admin").text
    assert "Try a demo account" not in page
    assert seed.DEMO_LOGINS["Admin"] not in page
    assert PASSWORD not in page


def test_the_nightly_reset_needs_the_secret(demo, client):
    db.session.query(Service).first().name = "Changed by a visitor"
    db.session.commit()
    url = "/internal/reset-demo"
    assert client.get(url).status_code == 404
    demo.config["CRON_SECRET"] = "s3cret"
    assert client.get(url).status_code == 404
    assert client.get(url, headers={"Authorization": "Bearer nope"}).status_code == 404
    assert client.get(url, headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert db.session.query(Service).filter_by(name="Changed by a visitor").count() == 0


def test_the_reset_is_off_outside_a_demo(demo, client):
    demo.config.update(CRON_SECRET="s3cret", DEMO_MODE=False)
    headers = {"Authorization": "Bearer s3cret"}
    assert client.get("/internal/reset-demo", headers=headers).status_code == 404


def test_create_admin_reads_the_environment(app, monkeypatch):
    runner = app.test_cli_runner()
    monkeypatch.setenv("ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    assert runner.invoke(args=["create-admin"]).exit_code == 1
    monkeypatch.setenv("ADMIN_PASSWORD", "a much longer one")
    result = runner.invoke(args=["create-admin"])
    assert result.exit_code == 0
    assert "a much longer one" not in result.output
    assert accounts.find_by_email("owner@example.com").is_admin


def test_seeding_never_overwrites_data_by_accident(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["seed-demo"]).exit_code == 0
    count = db.session.query(User).count()
    assert runner.invoke(args=["seed-demo"]).exit_code == 1
    assert db.session.query(User).count() == count


def test_no_folder_is_dropped_by_the_host(app):
    """Vercel leaves every folder called `public` out of the app, wherever it is."""
    assert [p for p in Path(app.root_path).rglob("public") if p.is_dir()] == []


def test_deploy_command_can_run_twice(demo):
    runner = demo.test_cli_runner()
    for _ in range(2):
        assert runner.invoke(args=["prepare-deploy"]).exit_code == 0
