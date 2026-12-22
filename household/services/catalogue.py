"""Services, packages and the professionals who offer them."""

from dataclasses import dataclass

from sqlalchemy import case, func, or_, select

from ..errors import NotFound
from ..extensions import db
from ..models import (
    Approval,
    Package,
    Professional,
    Review,
    Service,
    User,
)


def like(text: str) -> str:
    """Escape the wildcards in user input for use with ilike(..., escape="\\\\")."""
    escaped = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def matches(text: str, *columns):
    return or_(*(column.ilike(like(text), escape="\\") for column in columns))


# --- Reading ----------------------------------------------------------------------------


def _available():
    """SQL condition: approved and not blocked."""
    return (
        (Professional.approval == Approval.APPROVED)
        & (Professional.user_id == User.id)
        & User.is_blocked.is_(False)
    )


def get_service(service_id: int, *, active_only: bool = True) -> Service:
    service = db.session.get(Service, service_id)
    if not service or (active_only and not service.is_active):
        raise NotFound
    return service


def search_services(text: str = "", pin_code: str = "") -> list[Service]:
    """Active services by name, package or description, limited to those with a
    professional near the PIN code when one is given."""
    query = select(Service).where(Service.is_active).order_by(Service.name)
    if text:
        in_package = select(Package.service_id).where(
            Package.is_active, matches(text, Package.name, Package.description)
        )
        query = query.where(
            or_(matches(text, Service.name, Service.description), Service.id.in_(in_package))
        )
    if pin_code:
        query = query.where(
            Service.id.in_(select(Professional.service_id).where(_available(), near(pin_code)))
        )
    return list(db.session.scalars(query))


def near(pin_code: str):
    """The first three digits of an Indian PIN code name its sorting district."""
    return Professional.pin_code.startswith(pin_code[:3], autoescape=True)


@dataclass(frozen=True)
class RatedProfessional:
    professional: Professional
    rating: float | None
    review_count: int


def _rated_query():
    return (
        select(Professional, func.avg(Review.rating), func.count(Review.id))
        .outerjoin(Review, Review.professional_id == Professional.id)
        .group_by(Professional.id)
    )


def _rated(rows) -> list[RatedProfessional]:
    return [RatedProfessional(p, round(float(r), 1) if r else None, n) for p, r, n in rows]


def professionals_for(service_id: int | None = None, pin_code: str = "") -> list[RatedProfessional]:
    """Available professionals: nearby first when a PIN code is given, then the best rated."""
    query = _rated_query().where(_available())
    if service_id:
        query = query.where(Professional.service_id == service_id)
    order = [func.coalesce(func.avg(Review.rating), 0).desc(), Professional.full_name]
    if pin_code:
        order.insert(0, case((near(pin_code), 0), else_=1))
    return _rated(db.session.execute(query.order_by(*order)))


def get_available_professional(professional_id: int) -> RatedProfessional:
    rows = db.session.execute(
        _rated_query().where(_available(), Professional.id == professional_id)
    )
    found = _rated(rows)
    if not found:
        raise NotFound
    return found[0]
