"""Services, packages and the professionals who offer them."""

from dataclasses import dataclass

from sqlalchemy import case, func, or_, select

from ..errors import InvalidInput, NotFound
from ..extensions import db
from ..models import (
    Approval,
    Package,
    Professional,
    Review,
    Service,
    ServiceRequest,
    User,
)
from .availability import can_take_jobs, in_district


def like(text: str) -> str:
    """Escape the wildcards in user input for use with ilike(..., escape="\\\\")."""
    escaped = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def matches(text: str, *columns):
    return or_(*(column.ilike(like(text), escape="\\") for column in columns))


# --- Reading ----------------------------------------------------------------------------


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
            Service.id.in_(
                select(Professional.service_id).where(
                    can_take_jobs(), in_district(Professional.pin_code, pin_code)
                )
            )
        )
    return list(db.session.scalars(query))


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
    """Available professionals, best rated first. With a PIN code, only those who cover it."""
    query = _rated_query().where(can_take_jobs())
    if service_id:
        query = query.where(Professional.service_id == service_id)
    if pin_code:
        query = query.where(in_district(Professional.pin_code, pin_code))
    best_first = func.coalesce(func.avg(Review.rating), 0).desc()
    return _rated(db.session.execute(query.order_by(best_first, Professional.full_name)))


def all_professionals(text: str = "", approval: str = "") -> list[RatedProfessional]:
    """For the admin: everyone, waiting for approval first."""
    query = (
        _rated_query()
        .join(User, User.id == Professional.user_id)
        .join(Service, Service.id == Professional.service_id)
    )
    if approval:
        query = query.where(Professional.approval == approval)
    if text:
        query = query.where(
            matches(
                text,
                Professional.full_name,
                User.email,
                Professional.city,
                Professional.pin_code,
                Service.name,
            )
        )
    waiting_first = case((Professional.approval == Approval.PENDING, 0), else_=1)
    return _rated(db.session.execute(query.order_by(waiting_first, Professional.full_name)))


def get_available_professional(professional_id: int) -> RatedProfessional:
    rows = db.session.execute(
        _rated_query().where(can_take_jobs(), Professional.id == professional_id)
    )
    found = _rated(rows)
    if not found:
        raise NotFound
    return found[0]


def rating_of_service(service_id: int) -> tuple[float | None, int]:
    average, number = db.session.execute(
        select(func.avg(Review.rating), func.count(Review.id))
        .join(ServiceRequest, ServiceRequest.id == Review.request_id)
        .where(ServiceRequest.service_id == service_id)
    ).one()
    return (round(float(average), 1) if average else None), number


def reviews_with_words(limit: int, **which) -> list[Review]:
    """The newest reviews that say something, for one service_id or professional_id."""
    query = (
        select(Review)
        .join(ServiceRequest, ServiceRequest.id == Review.request_id)
        .where(Review.remarks != "")
    )
    for column, value in which.items():
        query = query.where(getattr(ServiceRequest, column) == value)
    return list(db.session.scalars(query.order_by(Review.created_at.desc()).limit(limit)))


def popular_jobs(limit: int) -> list[Package]:
    return list(
        db.session.scalars(
            select(Package)
            .join(ServiceRequest, ServiceRequest.package_id == Package.id)
            .join(Service, Service.id == Package.service_id)
            .where(Package.is_active, Service.is_active)
            .group_by(Package.id)
            .order_by(func.count(ServiceRequest.id).desc(), Package.id)
            .limit(limit)
        )
    )


# --- Admin changes ----------------------------------------------------------------------


def _check_name_free(model, name: str, current, *conditions) -> None:
    query = select(model).where(func.lower(model.name) == name.lower(), *conditions)
    if current is not None:
        query = query.where(model.id != current.id)
    if db.session.scalar(query):
        raise InvalidInput(f"“{name}” already exists. Choose another name.")


def save_service(service: Service | None, **values) -> Service:
    _check_name_free(Service, values["name"], service)
    if service is None:
        service = Service()
        db.session.add(service)
    for field, value in values.items():
        setattr(service, field, value)
    db.session.commit()
    return service


def save_package(service: Service, package: Package | None, **values) -> Package:
    _check_name_free(Package, values["name"], package, Package.service_id == service.id)
    if package is None:
        package = Package(service=service)
        db.session.add(package)
    for field, value in values.items():
        setattr(package, field, value)
    db.session.commit()
    return package


def _is_used(model, column, item_id: int) -> bool:
    return db.session.scalar(select(model.id).where(column == item_id).limit(1)) is not None


def delete_service(service: Service) -> bool:
    """Delete a service nobody has used. One with bookings or professionals is retired
    instead, so past requests still make sense. Returns True if it was really deleted."""
    used = _is_used(ServiceRequest, ServiceRequest.service_id, service.id) or _is_used(
        Professional, Professional.service_id, service.id
    )
    if used:
        service.is_active = False
    else:
        for package in service.packages:
            db.session.delete(package)
        db.session.flush()
        db.session.delete(service)
    db.session.commit()
    return not used


def delete_package(package: Package) -> bool:
    used = _is_used(ServiceRequest, ServiceRequest.package_id, package.id)
    if used:
        package.is_active = False
    else:
        db.session.delete(package)
    db.session.commit()
    return not used


def restore(item: Service | Package) -> None:
    item.is_active = True
    db.session.commit()
