import os
import re
from datetime import timedelta
from io import BytesIO

import pytest
from flask.testing import FlaskClient

from household import create_app
from household.clock import today
from household.extensions import db
from household.models import (
    Approval,
    Customer,
    Document,
    Package,
    Professional,
    Role,
    Service,
    ServiceRequest,
    User,
)
from household.services import lifecycle
from household.services.accounts import save_admin

PASSWORD = "correct horse 9"
PDF = b"%PDF-1.4\n% a tiny test file\n"


class SeparateRequests(FlaskClient):
    """Gives each request its own app context and database session, as on a real server."""

    def open(self, *args, **kwargs):
        with self.application.app_context():
            response = super().open(*args, buffered=True, **kwargs)
        db.session.expire_all()
        return response


@pytest.fixture(scope="session")
def password_hash():
    from werkzeug.security import generate_password_hash

    return generate_password_hash(PASSWORD)


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "PRODUCTION": False,
            "SECRET_KEY": "only for tests",
            "SQLALCHEMY_DATABASE_URI": os.environ.get("TEST_DATABASE_URL")
            or f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "WTF_CSRF_ENABLED": False,
            "DEMO_MODE": False,
            "DEMO_PASSWORD": PASSWORD,
            "CRON_SECRET": "",
        }
    )
    app.test_client_class = SeparateRequests
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.engine.dispose()


class World:
    """Builds the people and records a test needs."""

    def __init__(self, app, password_hash):
        self.app = app
        self.password_hash = password_hash
        self.plumbing = self.service("Plumbing")
        self.cleaning = self.service("Home cleaning")

    def service(self, name, price=250):
        service = Service(
            name=name, description=f"All kinds of {name}", base_price=price, duration_minutes=45
        )
        service.packages = [
            Package(name=f"{name} plus", description="More work", price=900, duration_minutes=90)
        ]
        db.session.add(service)
        db.session.commit()
        return service

    def _user(self, name, role):
        return User(email=f"{name}@example.com", password_hash=self.password_hash, role=role)

    def customer(self, name="asha", pin_code="600036"):
        person = Customer(
            user=self._user(name, Role.CUSTOMER),
            full_name=name.capitalize(),
            phone="6000000001",
            address=f"1 {name.capitalize()} Street",
            city="Chennai",
            pin_code=pin_code,
        )
        db.session.add(person)
        db.session.commit()
        return person

    def professional(
        self,
        name="ravi",
        service=None,
        approval=Approval.APPROVED,
        pin_code="600020",
        document=True,
    ):
        person = Professional(
            user=self._user(name, Role.PROFESSIONAL),
            service=service or self.plumbing,
            full_name=name.capitalize(),
            phone="6000000002",
            address=f"2 {name.capitalize()} Street",
            city="Chennai",
            pin_code=pin_code,
            experience_years=5,
            description="Careful and quick",
            approval=approval,
        )
        if document:
            person.document = Document(
                filename="id.pdf", content_type="application/pdf", size_bytes=len(PDF), data=PDF
            )
        db.session.add(person)
        db.session.commit()
        return person

    def admin(self):
        return save_admin("boss@example.com", PASSWORD)

    def request(self, customer, service=None, professional=None, package=None, days=2):
        return lifecycle.create(
            customer,
            service_id=(service or self.plumbing).id,
            package_id=package.id if package else None,
            professional_id=professional.id if professional else None,
            scheduled_date=today() + timedelta(days=days),
            slot="morning",
            address=customer.address,
            city=customer.city,
            pin_code=customer.pin_code,
            notes="The tap drips",
        )

    def assigned(self, customer, professional):
        request = self.request(customer)
        lifecycle.accept(request, professional)
        return request

    def closed(self, customer, professional):
        request = self.assigned(customer, professional)
        lifecycle.close(request, customer.user)
        return request

    def sign_in(self, person):
        """A browser signed in as this person."""
        user = person if isinstance(person, User) else person.user
        client = self.app.test_client()
        response = client.post("/login", data={"email": user.email, "password": PASSWORD})
        assert response.status_code == 302, response.text
        return client

    @staticmethod
    def reload(request):
        db.session.expire_all()
        return db.session.get(ServiceRequest, request.id)


@pytest.fixture
def world(app, password_hash):
    return World(app, password_hash)


@pytest.fixture
def client(app):
    return app.test_client()


def upload(data=PDF, name="certificate.pdf"):
    return (BytesIO(data), name)


def text_of(response) -> str:
    """The visible text, on one line."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", response.text))
