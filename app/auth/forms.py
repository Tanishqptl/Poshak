# Auth forms for login and registration.
# Uses WTForms for validation and CSRF protection.

from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField
from wtforms.validators import DataRequired, Length, Email, EqualTo, ValidationError
from werkzeug.security import check_password_hash
from app.db import get_db_connection


class LoginForm(FlaskForm):
    """Form for user login."""

    email = StringField(
        "Email",
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=255, message="Email must be 255 characters or less."),
        ],
        render_kw={"class": "form-control", "placeholder": "you@example.com", "autocomplete": "email"},
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Password is required."),
        ],
        render_kw={"class": "form-control", "placeholder": "Enter your password", "autocomplete": "current-password"},
    )

    remember_me = BooleanField("Remember Me", render_kw={"class": "form-check-input"})

    submit = SubmitField("Log In", render_kw={"class": "btn btn-primary w-100"})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None

    def validate_password(self, field):
        """Check if email exists and password matches."""
        if self.email.data:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute("SELECT * FROM users WHERE email = %s", (self.email.data.lower(),))
                self.user = cursor.fetchone()
            finally:
                cursor.close()
                connection.close()

            if not self.user:
                raise ValidationError("Invalid email or password.")
            if not check_password_hash(self.user["password_hash"], field.data):
                raise ValidationError("Invalid email or password.")


class RegisterForm(FlaskForm):
    """Form for customer registration."""

    name = StringField(
        "Full Name",
        validators=[
            DataRequired(message="Name is required."),
            Length(min=2, max=100, message="Name must be between 2 and 100 characters."),
        ],
        render_kw={"class": "form-control", "placeholder": "John Doe", "autocomplete": "name"},
    )

    email = StringField(
        "Email",
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Enter a valid email address."),
            Length(max=255, message="Email must be 255 characters or less."),
        ],
        render_kw={"class": "form-control", "placeholder": "you@example.com", "autocomplete": "email"},
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Password is required."),
            Length(min=8, message="Password must be at least 8 characters."),
        ],
        render_kw={"class": "form-control", "placeholder": "Create a password", "autocomplete": "new-password"},
    )

    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(message="Please confirm your password."),
            EqualTo("password", message="Passwords must match."),
        ],
        render_kw={"class": "form-control", "placeholder": "Confirm password", "autocomplete": "new-password"},
    )

    submit = SubmitField("Create Account", render_kw={"class": "btn btn-primary w-100"})

    def validate_email(self, field):
        """Check if email is already registered."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM users WHERE email = %s", (field.data.lower(),))
            if cursor.fetchone():
                raise ValidationError("This email is already registered.")
        finally:
            cursor.close()
            connection.close()