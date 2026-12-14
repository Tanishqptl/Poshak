# Auth routes for Poshak e-commerce application.
# Provides login, registration, and logout functionality.

from flask import render_template, redirect, url_for, flash, request, session
from app.auth import auth_bp
from app.auth.forms import LoginForm, RegisterForm
from app.db import get_db_connection
from werkzeug.security import generate_password_hash


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Handle user login."""
    # Redirect if already logged in
    if "user_id" in session:
        return redirect(url_for("home"))

    form = LoginForm()

    if form.validate_on_submit():
        user = form.user

        # Reject admin users from customer login page
        if user["role"] == "admin":
            flash("Please use the admin login page.", "warning")
            return render_template("auth/login.html", form=form)

        session["user_id"] = user["id"]
        session["user_email"] = user["email"]
        session["user_name"] = user["name"]
        session["user_role"] = user["role"]

        flash(f"Welcome back, {user['name']}!", "success")

        # Redirect to next page or home
        next_page = request.args.get("next")
        if next_page and next_page.startswith("/"):
            return redirect(next_page)

        # Redirect admin users to admin dashboard
        if user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))

        return redirect(url_for("home"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Handle customer registration."""
    # Redirect if already logged in
    if "user_id" in session:
        return redirect(url_for("home"))

    form = RegisterForm()

    if form.validate_on_submit():
        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            password_hash = generate_password_hash(form.password.data)
            cursor.execute(
                """
                INSERT INTO users (email, password_hash, name, role)
                VALUES (%s, %s, %s, %s)
                """,
                (form.email.data.lower(), password_hash, form.name.data, "customer"),
            )
            connection.commit()
            flash("Account created successfully! Please log in.", "success")
            return redirect(url_for("auth.login"))
        except Exception as e:
            connection.rollback()
            flash(f"Registration failed: {str(e)}", "danger")
        finally:
            cursor.close()
            connection.close()

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Handle user logout."""
    user_name = session.get("user_name", "User")
    session.clear()
    flash(f"Goodbye, {user_name}! You have been logged out.", "info")
    return redirect(url_for("home"))