"""Database tables."""

from datetime import date, datetime
from enum import StrEnum

from flask_login import UserMixin
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from .clock import today, utcnow
from .extensions import db


class Role(StrEnum):
    ADMIN = "admin"
    CUSTOMER = "customer"
    PROFESSIONAL = "professional"


class Approval(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Status(StrEnum):
    REQUESTED = "requested"
    ASSIGNED = "assigned"
    CLOSED = "closed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


# What people see. A booking page is more exact: see ServiceRequest.stage.
STATUS_LABELS = {
    Status.REQUESTED: "Waiting",
    Status.ASSIGNED: "Confirmed",
    Status.CLOSED: "Done",
    Status.REJECTED: "Declined",
    Status.CANCELLED: "Cancelled",
}


class Slot(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"


SLOT_LABELS = {
    Slot.MORNING: "Morning, 9 am to 12 pm",
    Slot.AFTERNOON: "Afternoon, 12 pm to 4 pm",
    Slot.EVENING: "Evening, 4 pm to 8 pm",
}
SLOT_STARTS = {Slot.MORNING: 9, Slot.AFTERNOON: 12, Slot.EVENING: 16}  # hour of the day


def _one_of(column: str, values: type[StrEnum]) -> CheckConstraint:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class User(UserMixin, db.Model):
    """A login. Customers and professionals each have one matching profile row."""

    __tablename__ = "users"
    __table_args__ = (_one_of("role", Role),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), index=True)
    is_blocked: Mapped[bool] = mapped_column(default=False)
    blocked_reason: Mapped[str | None] = mapped_column(String(300))
    # Part of the login cookie: raising it signs the user out everywhere.
    session_version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    customer: Mapped["Customer | None"] = relationship(back_populates="user")
    professional: Mapped["Professional | None"] = relationship(back_populates="user")

    def get_id(self) -> str:
        return f"{self.id}:{self.session_version}"

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_customer(self) -> bool:
        return self.role == Role.CUSTOMER

    @property
    def is_professional(self) -> bool:
        return self.role == Role.PROFESSIONAL

    @property
    def profile(self):
        return self.customer or self.professional

    @property
    def display_name(self) -> str:
        return self.profile.full_name if self.profile else "Admin"


class Customer(db.Model):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(10))
    address: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(60))
    pin_code: Mapped[str] = mapped_column(String(6), index=True)

    user: Mapped[User] = relationship(back_populates="customer")
    requests: Mapped[list["ServiceRequest"]] = relationship(back_populates="customer")


class Service(db.Model):
    """A trade, such as plumbing. Its base price covers the basic visit."""

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("base_price > 0", name="base_price"),
        CheckConstraint("duration_minutes > 0", name="duration"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(400))
    visit_name: Mapped[str] = mapped_column(String(80))
    visit_description: Mapped[str] = mapped_column(String(300))
    includes: Mapped[str] = mapped_column(Text, default="")  # one point on each line
    icon: Mapped[str] = mapped_column(String(30), default="tools")
    base_price: Mapped[int]  # whole rupees
    duration_minutes: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    packages: Mapped[list["Package"]] = relationship(
        back_populates="service", order_by="Package.price"
    )
    professionals: Mapped[list["Professional"]] = relationship(back_populates="service")

    @property
    def included_points(self) -> list[str]:
        return [line.strip() for line in self.includes.splitlines() if line.strip()]

    @property
    def lowest_price(self) -> int:
        return min([self.base_price, *(p.price for p in self.active_packages)])

    @property
    def active_packages(self) -> list["Package"]:
        return [p for p in self.packages if p.is_active]


class Package(db.Model):
    """A fixed-price job within a service, such as "Tap replacement"."""

    __tablename__ = "packages"
    __table_args__ = (
        UniqueConstraint("service_id", "name"),
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("duration_minutes > 0", name="duration"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300))
    price: Mapped[int]
    duration_minutes: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=True)

    service: Mapped[Service] = relationship(back_populates="packages")


class Professional(db.Model):
    __tablename__ = "professionals"
    __table_args__ = (
        _one_of("approval", Approval),
        CheckConstraint("experience_years BETWEEN 0 AND 60", name="experience"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(10))
    address: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(60))
    pin_code: Mapped[str] = mapped_column(String(6), index=True)
    experience_years: Mapped[int]
    description: Mapped[str] = mapped_column(String(500), default="")
    # One character for each day from Monday: "1" is a working day.
    working_days: Mapped[str] = mapped_column(String(7), default="1111110")
    approval: Mapped[str] = mapped_column(String(20), default=Approval.PENDING, index=True)
    approval_note: Mapped[str | None] = mapped_column(String(300))
    reviewed_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(back_populates="professional")
    service: Mapped[Service] = relationship(back_populates="professionals")
    document: Mapped["Document | None"] = relationship(back_populates="professional")
    requests: Mapped[list["ServiceRequest"]] = relationship(back_populates="professional")
    reviews: Mapped[list["Review"]] = relationship(back_populates="professional")

    @property
    def is_approved(self) -> bool:
        return self.approval == Approval.APPROVED

    def works_on(self, day: date) -> bool:
        return self.working_days[day.weekday()] == "1"


class Document(db.Model):
    """The proof a professional uploads. The bytes live in the database, so there is no
    public file to find, and the same code works on hosts without a permanent disk."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    professional_id: Mapped[int] = mapped_column(ForeignKey("professionals.id"), unique=True)
    filename: Mapped[str] = mapped_column(String(120))
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int]
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary))
    uploaded_at: Mapped[datetime] = mapped_column(default=utcnow)

    professional: Mapped[Professional] = relationship(back_populates="document")


class ServiceRequest(db.Model):
    """One booking. While it is `requested`, professional_id is empty for an open request
    or names the one professional the customer asked for."""

    __tablename__ = "service_requests"
    __table_args__ = (
        _one_of("status", Status),
        _one_of("slot", Slot),
        # The database itself refuses to give one professional two jobs at the same time.
        Index(
            "uq_one_job_per_slot",
            "professional_id",
            "scheduled_date",
            "slot",
            unique=True,
            sqlite_where=text("status = 'assigned'"),
            postgresql_where=text("status = 'assigned'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    professional_id: Mapped[int | None] = mapped_column(ForeignKey("professionals.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=Status.REQUESTED, index=True)
    scheduled_date: Mapped[date] = mapped_column(index=True)
    slot: Mapped[str] = mapped_column(String(20))
    # Copied when booking, so later profile or price changes do not rewrite history.
    address: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(60))
    pin_code: Mapped[str] = mapped_column(String(6), index=True)
    price: Mapped[int]
    notes: Mapped[str] = mapped_column(Text, default="")
    date_of_request: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    # The customer gives this code to the professional at the door.
    start_code: Mapped[str | None] = mapped_column(String(4))
    started_at: Mapped[datetime | None]
    date_of_completion: Mapped[datetime | None]

    service: Mapped[Service] = relationship()
    package: Mapped[Package | None] = relationship()
    customer: Mapped[Customer] = relationship(back_populates="requests")
    professional: Mapped[Professional | None] = relationship(back_populates="requests")
    review: Mapped["Review | None"] = relationship(back_populates="request")
    payment: Mapped["Payment | None"] = relationship(back_populates="request")
    events: Mapped[list["RequestEvent"]] = relationship(
        back_populates="request", order_by="RequestEvent.id"
    )

    @property
    def title(self) -> str:
        return self.package.name if self.package else self.service.visit_name

    @property
    def stage(self) -> str:
        """The status in the words people see."""
        if self.status == Status.REQUESTED and self.scheduled_date < today():
            return "Needs a new time"
        if self.status == Status.ASSIGNED and self.started_at:
            return "In progress"
        return STATUS_LABELS[Status(self.status)]

    @property
    def slot_label(self) -> str:
        return SLOT_LABELS[Slot(self.slot)]


class RequestEvent(db.Model):
    """One line of a request's history."""

    __tablename__ = "request_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    message: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    request: Mapped[ServiceRequest] = relationship(back_populates="events")


class Decline(db.Model):
    """A professional passed on an open request. It stays open for the others."""

    __tablename__ = "declines"

    request_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), primary_key=True)
    professional_id: Mapped[int] = mapped_column(ForeignKey("professionals.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), unique=True)
    professional_id: Mapped[int] = mapped_column(ForeignKey("professionals.id"), index=True)
    rating: Mapped[int]
    remarks: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    request: Mapped[ServiceRequest] = relationship(back_populates="review")
    professional: Mapped[Professional] = relationship(back_populates="reviews")


class Payment(db.Model):
    """A pretend payment. Only the last four digits of the test card are kept."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), unique=True)
    amount: Mapped[int]
    card_last4: Mapped[str] = mapped_column(String(4))
    reference: Mapped[str] = mapped_column(String(20), unique=True)
    paid_at: Mapped[datetime] = mapped_column(default=utcnow)

    request: Mapped[ServiceRequest] = relationship(back_populates="payment")


class Notification(db.Model):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("service_requests.id"))
    message: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    is_read: Mapped[bool] = mapped_column(default=False)


class LoginAttempt(db.Model):
    """Failed sign-ins, kept briefly to slow down password guessing."""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
