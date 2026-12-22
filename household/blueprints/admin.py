"""Pages for the admin: approvals, services, people, requests and summary."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from ..access import admin_required
from ..errors import ServiceError
from ..extensions import db
from ..forms import PackageForm, ReasonForm, ServiceForm
from ..models import (
    Approval,
    Package,
    Professional,
    Service,
)
from ..services import accounts, catalogue, reports
from ..web import attempt, flash_form_errors, go_back

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@admin_required
def home():
    return render_template(
        "admin/home.html",
        counts=reports.admin_counts(),
        waiting=catalogue.all_professionals(approval=Approval.PENDING),
        services=db.session.scalars(select(Service).order_by(Service.name)).all(),
    )


# --- Services and packages --------------------------------------------------------------


@bp.get("/services")
@admin_required
def services():
    found = db.session.scalars(
        select(Service).order_by(Service.is_active.desc(), Service.name)
    ).all()
    return render_template("admin/services.html", services=found)


def _service_form(service: Service | None):
    form = ServiceForm(obj=service)
    if form.validate_on_submit():
        try:
            saved = catalogue.save_service(service, **form.details())
        except ServiceError as error:
            form.name.errors = [str(error)]
        else:
            flash(f"{saved.name} is saved.", "success")
            return redirect(url_for("admin.edit_service", service_id=saved.id))
    return render_template("admin/service_form.html", form=form, service=service)


@bp.route("/services/new", methods=["GET", "POST"])
@admin_required
def new_service():
    return _service_form(None)


@bp.route("/services/<int:service_id>", methods=["GET", "POST"])
@admin_required
def edit_service(service_id):
    return _service_form(db.get_or_404(Service, service_id))


def _report_removal(name: str, deleted: bool) -> None:
    if deleted:
        flash(f"{name} is deleted.", "success")
    else:
        flash(f"{name} is in use, so it is hidden from customers instead of deleted.", "info")


@bp.post("/services/<int:service_id>/delete")
@admin_required
def delete_service(service_id):
    service = db.get_or_404(Service, service_id)
    name = service.name
    _report_removal(name, catalogue.delete_service(service))
    return redirect(url_for("admin.services"))


@bp.post("/services/<int:service_id>/restore")
@admin_required
def restore_service(service_id):
    service = db.get_or_404(Service, service_id)
    catalogue.restore(service)
    flash(f"{service.name} is available again.", "success")
    return redirect(url_for("admin.services"))


def _package_form(service: Service, package: Package | None):
    form = PackageForm(obj=package)
    if form.validate_on_submit():
        try:
            saved = catalogue.save_package(service, package, **form.details())
        except ServiceError as error:
            form.name.errors = [str(error)]
        else:
            flash(f"{saved.name} is saved.", "success")
            return redirect(url_for("admin.edit_service", service_id=service.id))
    return render_template("admin/package_form.html", form=form, service=service, package=package)


@bp.route("/services/<int:service_id>/packages/new", methods=["GET", "POST"])
@admin_required
def new_package(service_id):
    return _package_form(db.get_or_404(Service, service_id), None)


@bp.route("/packages/<int:package_id>", methods=["GET", "POST"])
@admin_required
def edit_package(package_id):
    package = db.get_or_404(Package, package_id)
    return _package_form(package.service, package)


@bp.post("/packages/<int:package_id>/delete")
@admin_required
def delete_package(package_id):
    package = db.get_or_404(Package, package_id)
    name, service_id = package.name, package.service_id
    _report_removal(name, catalogue.delete_package(package))
    return redirect(url_for("admin.edit_service", service_id=service_id))


@bp.post("/packages/<int:package_id>/restore")
@admin_required
def restore_package(package_id):
    package = db.get_or_404(Package, package_id)
    catalogue.restore(package)
    flash(f"{package.name} is available again.", "success")
    return redirect(url_for("admin.edit_service", service_id=package.service_id))


# --- People -----------------------------------------------------------------------------


@bp.get("/professionals")
@admin_required
def professionals():
    approval = request.args.get("approval", "")
    if approval not in set(Approval):
        approval = ""
    return render_template(
        "admin/professionals.html",
        rows=catalogue.all_professionals(approval=approval),
        approval=approval,
    )


@bp.get("/professionals/<int:professional_id>")
@admin_required
def professional_detail(professional_id):
    professional = db.get_or_404(Professional, professional_id)
    return render_template(
        "admin/professional.html",
        person=professional,
        rating=reports.rating_of(professional),
        reason_form=ReasonForm(),
    )


@bp.post("/professionals/<int:professional_id>/approve")
@admin_required
def approve_professional(professional_id):
    professional = db.get_or_404(Professional, professional_id)
    attempt(
        accounts.review_professional,
        professional,
        approve=True,
        success=f"{professional.full_name} is approved and can take requests.",
    )
    return go_back(url_for("admin.professional_detail", professional_id=professional_id))


@bp.post("/professionals/<int:professional_id>/reject")
@admin_required
def reject_professional(professional_id):
    professional = db.get_or_404(Professional, professional_id)
    form = ReasonForm()
    if form.validate_on_submit():
        attempt(
            accounts.review_professional,
            professional,
            approve=False,
            note=form.reason.data,
            success=f"{professional.full_name} is rejected and can see your reason.",
        )
    else:
        flash_form_errors(form)
    return redirect(url_for("admin.professional_detail", professional_id=professional_id))
