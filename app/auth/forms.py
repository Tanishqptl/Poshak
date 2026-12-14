# Auth forms for login.
# Uses WTForms for validation and CSRF protection.

from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField
from wtforms.validators import DataRequired, Length, Email, ValidationError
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