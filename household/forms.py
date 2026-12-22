"""Form fields and their rules. The browser gets the same limits as HTML5 attributes,
and everything is checked again here on the server."""

import re
from datetime import timedelta

from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired
from wtforms import (
    EmailField,
    IntegerField,
    PasswordField,
    RadioField,
    SelectChoice,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TelField,
    TextAreaField,
)
from wtforms.fields import DateField
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)
from wtforms.widgets import CheckboxInput, ListWidget

from .clock import today
from .models import SLOT_LABELS
from .services.availability import BOOKING_DAYS

ICONS = {
    "tools": "Tools",
    "droplet": "Water drop",
    "lightning": "Electricity",
    "snow": "Snowflake",
    "brush": "Paint brush",
    "bucket": "Bucket",
    "scissors": "Scissors",
    "hammer": "Hammer",
    "bug": "Bug",
    "tv": "Appliance",
    "flower": "Flower",
    "truck": "Truck",
}
COMMON_PASSWORDS = {"password", "password1", "password123", "qwerty123", "12345678", "123456789"}


def _strip(value):
    return value.strip() if isinstance(value, str) else value


class BaseForm(FlaskForm):
    class Meta(FlaskForm.Meta):
        def bind_field(self, form, unbound_field, options):
            kind = unbound_field.field_class
            if issubclass(kind, StringField) and kind is not PasswordField:
                options = {**options, "filters": [_strip]}
            return unbound_field.bind(form=form, **options)

    def details(self, *leave_out: str) -> dict:
        """The submitted values, without the buttons and the CSRF token."""
        skip = {"csrf_token", "submit", *leave_out}
        return {name: value for name, value in self.data.items() if name not in skip}


def strong_password(form, field):
    password = field.data or ""
    if password.lower() in COMMON_PASSWORDS:
        raise ValidationError("That password is too easy to guess.")
    if not (re.search(r"[A-Za-z]", password) and re.search(r"[^A-Za-z]", password)):
        raise ValidationError("Use letters together with at least one number or symbol.")


def _name(label="Full name"):
    return StringField(
        label, validators=[DataRequired(), Length(2, 80)], render_kw={"autocomplete": "name"}
    )


def _phone():
    return TelField(
        "Mobile number",
        description="10 digits, without +91",
        validators=[
            DataRequired(),
            Regexp(r"^[6-9]\d{9}$", message="Enter a 10-digit Indian mobile number."),
        ],
        render_kw={
            "autocomplete": "tel-national",
            "inputmode": "numeric",
            "pattern": "[6-9][0-9]{9}",
            "maxlength": 10,
            "title": "10 digits, starting with 6, 7, 8 or 9",
        },
    )


def _address():
    return StringField(
        "Address",
        validators=[DataRequired(), Length(5, 200)],
        render_kw={"autocomplete": "street-address"},
    )


def _city():
    return StringField(
        "City",
        validators=[DataRequired(), Length(2, 60)],
        render_kw={"autocomplete": "address-level2"},
    )


def _pin_code():
    return StringField(
        "PIN code",
        validators=[
            DataRequired(),
            Regexp(r"^[1-9]\d{5}$", message="Enter a 6-digit PIN code."),
        ],
        render_kw={
            "autocomplete": "postal-code",
            "inputmode": "numeric",
            "pattern": "[1-9][0-9]{5}",
            "maxlength": 6,
            "title": "6 digits, not starting with 0",
        },
    )


def _new_password(label="Password"):
    return PasswordField(
        label,
        description="At least 8 characters, with a number or symbol",
        validators=[DataRequired(), Length(8, 128), strong_password],
        render_kw={"autocomplete": "new-password"},
    )


def _repeat_password(field_name: str):
    return PasswordField(
        "Repeat the password",
        validators=[DataRequired(), EqualTo(field_name, "The two passwords do not match.")],
        render_kw={"autocomplete": "new-password"},
    )


def _experience():
    return IntegerField("Years of experience", validators=[InputRequired(), NumberRange(0, 60)])


def _about():
    return TextAreaField(
        "About your work",
        description="What you do well. Customers see this on your profile.",
        validators=[DataRequired(), Length(20, 500)],
        render_kw={"rows": 3},
    )


def _document():
    return FileField(
        "ID or certificate",
        description="One PDF, PNG or JPG, up to 2 MB. Only you and the admin can open it.",
        validators=[FileRequired("Attach a file.")],
        render_kw={"accept": ".pdf,.png,.jpg,.jpeg", "data-max-bytes": 2 * 1024 * 1024},
    )


DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class WorkingDays:
    """Adds the days of the week to a form. The database keeps them as text like "1111100"."""

    days = SelectMultipleField(
        "Working days",
        coerce=int,
        choices=[SelectChoice(n, name) for n, name in enumerate(DAY_NAMES)],
        default=[0, 1, 2, 3, 4, 5],
        validators=[DataRequired("Choose at least one day.")],
        widget=ListWidget(prefix_label=False),
        option_widget=CheckboxInput(),
    )

    def details(self, *leave_out: str) -> dict:
        values = super().details("days", *leave_out)
        return {**values, "working_days": "".join("01"[n in self.days.data] for n in range(7))}


# --- Accounts ---------------------------------------------------------------------------


class LoginForm(BaseForm):
    email = EmailField(
        "Email",
        validators=[DataRequired(), Length(max=254)],
        render_kw={"autocomplete": "username"},
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(max=128)],
        render_kw={"autocomplete": "current-password"},
    )
    submit = SubmitField("Sign in")


class AccountForm(BaseForm):
    email = EmailField(
        "Email",
        validators=[DataRequired(), Email("Enter a valid email address."), Length(max=254)],
        render_kw={"autocomplete": "email"},
    )
    password = _new_password()
    repeat = _repeat_password("password")


class CustomerRegistrationForm(AccountForm):
    full_name = _name()
    phone = _phone()
    address = _address()
    city = _city()
    pin_code = _pin_code()
    submit = SubmitField("Create account")


class ProfessionalRegistrationForm(WorkingDays, AccountForm):
    full_name = _name()
    phone = _phone()
    service_id = SelectField("Your service", coerce=int, validators=[InputRequired()])
    experience_years = _experience()
    description = _about()
    address = _address()
    city = _city()
    pin_code = _pin_code()
    document = _document()
    submit = SubmitField("Send for approval")


class CustomerProfileForm(BaseForm):
    full_name = _name()
    phone = _phone()
    address = _address()
    city = _city()
    pin_code = _pin_code()
    submit = SubmitField("Save profile")


class ProfessionalProfileForm(WorkingDays, CustomerProfileForm):
    experience_years = _experience()
    description = _about()
    submit = SubmitField("Save profile")


class PasswordForm(BaseForm):
    current = PasswordField(
        "Current password",
        validators=[DataRequired()],
        render_kw={"autocomplete": "current-password"},
    )
    new = _new_password("New password")
    repeat = _repeat_password("new")
    submit = SubmitField("Change password")


class DocumentForm(BaseForm):
    document = _document()
    submit = SubmitField("Send for approval")


# --- Bookings ---------------------------------------------------------------------------


def bookable_date(form, field):
    if field.data < today():
        raise ValidationError("Choose today or a later date.")
    if field.data > today() + timedelta(days=BOOKING_DAYS - 1):
        raise ValidationError(f"You can book up to {BOOKING_DAYS} days ahead.")


class RequestDetailsForm(BaseForm):
    scheduled_date = DateField("Date", validators=[DataRequired(), bookable_date])
    slot = RadioField(
        "Time",
        choices=[SelectChoice(slot.value, label) for slot, label in SLOT_LABELS.items()],
        default="morning",
        validators=[DataRequired()],
    )
    address = _address()
    city = _city()
    pin_code = _pin_code()
    notes = TextAreaField(
        "What needs doing?",
        description="Optional. For example: the kitchen tap drips.",
        validators=[Optional(), Length(max=500)],
        render_kw={"rows": 3},
        default="",
    )
    submit = SubmitField("Save changes")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scheduled_date.render_kw = {
            "min": today().isoformat(),
            "max": (today() + timedelta(days=BOOKING_DAYS - 1)).isoformat(),
        }


class RescheduleForm(BaseForm):
    scheduled_date = DateField("Date", validators=[DataRequired(), bookable_date])
    slot = RadioField(
        "Time",
        choices=[SelectChoice(slot.value, label) for slot, label in SLOT_LABELS.items()],
        validators=[DataRequired()],
    )
    submit = SubmitField("Move the visit")


class StartForm(BaseForm):
    code = StringField(
        "Customer's code",
        validators=[DataRequired(), Regexp(r"^\d{4}$", message="The code has 4 digits.")],
        render_kw={
            "autocomplete": "off",
            "inputmode": "numeric",
            "pattern": "[0-9]{4}",
            "maxlength": 4,
            "title": "4 digits",
        },
    )
    submit = SubmitField("Start job")


class BookingForm(RequestDetailsForm):
    package_id = RadioField("What do you need?", coerce=int, default=0)
    professional_id = SelectField("Who should come?", coerce=int, default=0)
    submit = SubmitField("Send request")


class ReviewForm(BaseForm):
    rating = RadioField(
        "Rating",
        coerce=int,
        choices=[SelectChoice(n, f"{n} star" if n == 1 else f"{n} stars") for n in range(1, 6)],
        validators=[InputRequired("Choose a rating.")],
    )
    remarks = TextAreaField(
        "Remarks",
        description="Optional. Shown on the professional's profile.",
        validators=[Optional(), Length(max=500)],
        render_kw={"rows": 3},
        default="",
    )
    submit = SubmitField("Save review")


class PaymentForm(BaseForm):
    card_name = StringField(
        "Name on card",
        validators=[DataRequired(), Length(2, 80)],
        render_kw={"autocomplete": "off"},
    )
    card_number = StringField(
        "Test card number",
        validators=[
            DataRequired(),
            Regexp(r"^\d{4} ?\d{4} ?\d{4} ?\d{4}$", message="Enter the 16 digits of a test card."),
        ],
        render_kw={
            "autocomplete": "off",
            "inputmode": "numeric",
            "pattern": r"[0-9]{4} ?[0-9]{4} ?[0-9]{4} ?[0-9]{4}",
            "maxlength": 19,
            "title": "16 digits",
        },
    )
    expiry = StringField(
        "Expiry (MM/YY)",
        validators=[DataRequired(), Regexp(r"^(0[1-9]|1[0-2])/\d{2}$", message="Use MM/YY.")],
        render_kw={
            "autocomplete": "off",
            "pattern": "(0[1-9]|1[0-2])/[0-9]{2}",
            "maxlength": 5,
            "title": "MM/YY",
        },
    )
    cvv = StringField(
        "CVV",
        validators=[DataRequired(), Regexp(r"^\d{3}$", message="Enter 3 digits.")],
        render_kw={
            "autocomplete": "off",
            "inputmode": "numeric",
            "pattern": "[0-9]{3}",
            "maxlength": 3,
            "title": "3 digits",
        },
    )
    submit = SubmitField("Pay")

    def validate_expiry(self, field):
        month, year = int(field.data[:2]), 2000 + int(field.data[3:])
        if (year, month) < (today().year, today().month):
            raise ValidationError("This card has expired.")


# --- Admin ------------------------------------------------------------------------------


def _price(label):
    return IntegerField(label, validators=[InputRequired(), NumberRange(1, 100_000)])


def _duration():
    return IntegerField(
        "Time needed (minutes)", validators=[InputRequired(), NumberRange(10, 1440)]
    )


class ServiceForm(BaseForm):
    name = StringField("Service name", validators=[DataRequired(), Length(2, 80)])
    description = TextAreaField(
        "Description", validators=[DataRequired(), Length(10, 400)], render_kw={"rows": 3}
    )
    visit_name = StringField(
        "Name of the basic visit",
        description="For example: Plumber visit",
        validators=[DataRequired(), Length(2, 80)],
    )
    visit_description = TextAreaField(
        "What happens on the basic visit",
        validators=[DataRequired(), Length(10, 300)],
        render_kw={"rows": 2},
    )
    includes = TextAreaField(
        "What every booking includes",
        description="One point on each line.",
        validators=[Optional(), Length(max=600)],
        render_kw={"rows": 4},
        default="",
    )
    base_price = _price("Base price (₹)")
    duration_minutes = _duration()
    icon = SelectField("Photo and icon", choices=[SelectChoice(*item) for item in ICONS.items()])
    submit = SubmitField("Save service")


class PackageForm(BaseForm):
    name = StringField("Package name", validators=[DataRequired(), Length(2, 80)])
    description = TextAreaField(
        "Description", validators=[DataRequired(), Length(5, 300)], render_kw={"rows": 2}
    )
    price = _price("Price (₹)")
    duration_minutes = _duration()
    submit = SubmitField("Save package")


class ReasonForm(BaseForm):
    reason = StringField("Reason", validators=[DataRequired(), Length(5, 300)])
    submit = SubmitField("Confirm")
