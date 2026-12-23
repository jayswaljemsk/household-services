"""Sign in, register, profile and password."""

from io import BytesIO

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from wtforms import SelectChoice
from wtforms.widgets import PasswordInput

from ..access import professional_required
from ..errors import ServiceError
from ..extensions import db
from ..forms import (
    CustomerProfileForm,
    CustomerRegistrationForm,
    DocumentForm,
    LoginForm,
    PasswordForm,
    ProfessionalProfileForm,
    ProfessionalRegistrationForm,
)
from ..models import Document
from ..seed import DEMO_LOGINS
from ..services import accounts, catalogue, documents
from ..web import attempt, home_url, is_local_path

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_url())
    form = LoginForm()
    if form.validate_on_submit():
        try:
            user = accounts.sign_in(form.email.data, form.password.data, request.remote_addr or "")
        except ServiceError as error:
            flash(str(error), "danger")
        else:
            login_user(user)
            target = request.args.get("next")
            return redirect(target if is_local_path(target) else home_url())
    chosen = request.args.get("demo", "")
    demo_accounts = DEMO_LOGINS if current_app.config["DEMO_MODE"] else {}
    if chosen in demo_accounts and request.method == "GET":
        form.email.data = demo_accounts[chosen]
        form.password.data = current_app.config["DEMO_PASSWORD"]
        form.password.widget = PasswordInput(hide_value=False)
    return render_template("auth/login.html", form=form, demo_accounts=demo_accounts, chosen=chosen)


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("You are signed out.", "info")
    return redirect(url_for("public.home"))


@bp.get("/register")
def register():
    return render_template("auth/register.html")


@bp.route("/register/customer", methods=["GET", "POST"])
def register_customer():
    if current_user.is_authenticated:
        return redirect(home_url())
    form = CustomerRegistrationForm()
    if form.validate_on_submit():
        try:
            user = accounts.register_customer(**form.details("repeat"))
        except ServiceError as error:
            form.email.errors = [str(error)]
        else:
            login_user(user)
            flash(f"Welcome, {user.display_name}.", "success")
            target = request.args.get("next")
            return redirect(target if is_local_path(target) else home_url())
    return render_template("auth/register_customer.html", form=form)


@bp.route("/register/professional", methods=["GET", "POST"])
def register_professional():
    if current_user.is_authenticated:
        return redirect(home_url())
    form = ProfessionalRegistrationForm()
    form.service_id.choices = [SelectChoice(s.id, s.name) for s in catalogue.search_services()]
    if form.validate_on_submit():
        document = None
        try:
            document = documents.check_upload(form.document.data)
        except ServiceError as error:
            form.document.errors = [str(error)]
        if document:
            try:
                user = accounts.register_professional(
                    **form.details("repeat", "document"), document=document
                )
            except ServiceError as error:
                form.email.errors = [str(error)]
            else:
                login_user(user)
                return redirect(home_url())
    return render_template("auth/register_professional.html", form=form)


def _profile_form(**kwargs):
    profile = current_user.profile
    if current_user.is_customer:
        return CustomerProfileForm(obj=profile, **kwargs)
    days = [n for n, works in enumerate(profile.working_days) if works == "1"]
    return ProfessionalProfileForm(obj=profile, days=days, **kwargs)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if current_user.is_admin:
        return render_template("auth/profile.html", form=None, password_form=PasswordForm())
    form = _profile_form()
    if form.validate_on_submit():
        accounts.update_profile(current_user, **form.details())
        flash("Your profile is saved.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html", form=form, password_form=PasswordForm())


@bp.post("/profile/password")
@login_required
def change_password():
    form = PasswordForm()
    if form.validate_on_submit():
        try:
            accounts.change_password(current_user, form.current.data, form.new.data)
        except ServiceError as error:
            form.current.errors = [str(error)]
        else:
            login_user(current_user._get_current_object())
            flash("Your password is changed. Other devices are signed out.", "success")
            return redirect(url_for("auth.profile"))
    profile_form = None if current_user.is_admin else _profile_form(formdata=None)
    return render_template("auth/profile.html", form=profile_form, password_form=form), 400


@bp.post("/profile/document")
@professional_required
def replace_document():
    form = DocumentForm()
    if not form.validate_on_submit():
        flash("Attach a PDF, PNG or JPG first.", "danger")
        return redirect(url_for("professional.home"))
    attempt(
        lambda: accounts.replace_document(
            current_user.professional, documents.check_upload(form.document.data)
        ),
        success="Your document is with the admin.",
    )
    return redirect(url_for("professional.home"))


@bp.get("/documents/<int:document_id>")
@login_required
def document(document_id):
    """Only the admin and the professional who uploaded it can open a document."""
    found = db.session.get(Document, document_id)
    is_owner = (
        found
        and current_user.professional
        and found.professional_id == current_user.professional.id
    )
    if not found or not (current_user.is_admin or is_owner):
        abort(404)
    return send_file(BytesIO(found.data), mimetype=found.content_type, download_name=found.filename)
