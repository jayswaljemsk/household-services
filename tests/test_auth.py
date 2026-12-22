"""Registering, signing in and staying signed in."""

import pytest
from conftest import PASSWORD, PDF, text_of, upload

from household import create_app
from household.extensions import db
from household.models import LoginAttempt, User
from household.services import accounts

CUSTOMER = {
    "email": "New.Person@Example.com",
    "password": PASSWORD,
    "repeat": PASSWORD,
    "full_name": "New Person",
    "phone": "6000000009",
    "address": "12 Some Street",
    "city": "Chennai",
    "pin_code": "600036",
}


def professional_form(world, **changes):
    return {
        **CUSTOMER,
        "service_id": world.plumbing.id,
        "experience_years": 3,
        "description": "I fix taps, drains and tanks.",
        "document": upload(),
        **changes,
    }


def test_password_is_stored_hashed(client, world):
    client.post("/register/customer", data=CUSTOMER)
    stored = accounts.find_by_email(CUSTOMER["email"]).password_hash
    assert PASSWORD not in stored
    assert stored.startswith("scrypt:")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("email", "not-an-email", "valid email"),
        ("password", "short1", "between 8 and 128"),
        ("password", "onlyletters", "number or symbol"),
        ("password", "password123", "too easy"),
        ("repeat", "different 1", "do not match"),
        ("phone", "12345", "10-digit"),
        ("phone", "1234567890", "10-digit"),
        ("pin_code", "012345", "6-digit"),
        ("pin_code", "60003", "6-digit"),
        ("full_name", "   ", "required"),
    ],
)
def test_registration_checks_each_field(client, world, field, value, message):
    response = client.post("/register/customer", data={**CUSTOMER, field: value})
    assert response.status_code == 200
    assert message in response.text
    assert db.session.query(User).count() == 0


def test_email_can_only_be_used_once(client, world):
    client.post("/register/customer", data=CUSTOMER)
    client.post("/logout")
    again = {**CUSTOMER, "email": "new.person@example.com"}
    assert "already exists" in client.post("/register/customer", data=again).text


def test_nobody_can_register_as_admin(client, world):
    client.post("/register/customer", data={**CUSTOMER, "role": "admin"})
    assert accounts.find_by_email(CUSTOMER["email"]).role == "customer"


@pytest.mark.parametrize(
    ("file", "message"),
    [
        (upload(b"MZ this is a program", "certificate.pdf"), "not a PDF"),
        (upload(b"<script>alert(1)</script>", "photo.png"), "not a PDF"),
        (upload(PDF + b"x" * (2 * 1024 * 1024), "big.pdf"), "too big"),
        (upload(b"", "empty.pdf"), "not a PDF"),
    ],
)
def test_bad_documents_are_refused(client, world, file, message):
    response = client.post("/register/professional", data=professional_form(world, document=file))
    assert message in response.text
    assert db.session.query(User).count() == 0


def test_uploaded_name_is_cleaned(client, world):
    data = professional_form(world, document=upload(PDF, "../../etc/pass wd.html"))
    client.post("/register/professional", data=data)
    document = accounts.find_by_email(CUSTOMER["email"]).professional.document
    assert document.filename == "etc_pass_wd.pdf"


def test_wrong_password_and_unknown_email_look_the_same(client, world):
    world.customer()
    wrong = client.post("/login", data={"email": "asha@example.com", "password": "nope"})
    unknown = client.post("/login", data={"email": "nobody@example.com", "password": "nope"})
    message = "The email or password is not right."
    assert message in text_of(wrong)
    assert message in text_of(unknown)


def test_a_good_sign_in_clears_failed_attempts(client, world):
    person = world.customer()
    client.post("/login", data={"email": person.user.email, "password": "wrong"})
    world.sign_in(person)
    assert db.session.query(LoginAttempt).count() == 0


def test_changing_the_password_needs_the_current_one(world):
    client = world.sign_in(world.customer())
    new = "another horse 7"
    response = client.post(
        "/profile/password", data={"current": "wrong", "new": new, "repeat": new}
    )
    assert "current password is not right" in response.text


def test_profile_can_be_edited(world):
    person = world.customer()
    client = world.sign_in(person)
    data = {
        "full_name": "Asha Kumar",
        "phone": "6000000077",
        "address": "9 New Road",
        "city": "Pune",
        "pin_code": "411001",
    }
    client.post("/profile", data=data)
    db.session.refresh(person)
    assert (person.full_name, person.city) == ("Asha Kumar", "Pune")


def test_production_refuses_to_start_without_a_secret_key(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/x")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()
