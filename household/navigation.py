"""The links in the header and in the tab bar on phones."""

from dataclasses import dataclass

from flask import request, url_for
from flask_login import current_user


@dataclass(frozen=True)
class Link:
    endpoint: str
    label: str
    icon: str
    also: tuple[str, ...] = ()  # other pages that belong to this link

    @property
    def url(self) -> str:
        return url_for(self.endpoint)

    @property
    def is_current(self) -> bool:
        return request.endpoint in (self.endpoint, *self.also)


SERVICES = Link("public.services", "Services", "grid", ("public.service", "customer.book"))
NOTIFICATIONS = Link("notifications.index", "Notifications", "bell")
PROFILE = Link("auth.profile", "Profile", "person", ("auth.change_password",))

CUSTOMER = [
    Link("customer.home", "Home", "house"),
    SERVICES,
    Link(
        "customer.bookings",
        "Bookings",
        "calendar3",
        ("customer.request_detail", "customer.edit_request", "customer.reschedule_request"),
    ),
]
PROFESSIONAL = [
    Link("professional.home", "Today", "house"),
    Link("professional.search", "Jobs", "calendar3", ("professional.request_detail",)),
    Link("professional.summary", "Earnings", "wallet"),
]
ADMIN = [
    Link("admin.home", "Dashboard", "house"),
    Link("admin.professionals", "Professionals", "briefcase", ("admin.professional_detail",)),
    Link("admin.customers", "Customers", "people", ("admin.customer_detail",)),
    Link("admin.requests", "Requests", "calendar3", ("admin.request_detail",)),
    Link(
        "admin.services",
        "Services",
        "grid",
        ("admin.new_service", "admin.edit_service", "admin.new_package", "admin.edit_package"),
    ),
    Link("admin.summary", "Summary", "bar-chart"),
]


def main_links() -> list[Link]:
    if not current_user.is_authenticated:
        return [SERVICES]
    if current_user.is_admin:
        return ADMIN
    if current_user.is_customer:
        return CUSTOMER
    return PROFESSIONAL if current_user.professional.is_approved else PROFESSIONAL[:1]


def tab_links() -> list[Link]:
    """What fits at the bottom of a phone. The admin has a row of links at the top instead."""
    if not current_user.is_authenticated or current_user.is_admin:
        return []
    return [*main_links(), NOTIFICATIONS, PROFILE]
