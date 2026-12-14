# Admin decorators for role-based access control.

from functools import wraps
from flask import session, redirect, url_for, flash, request


def admin_required(f):
    """Decorator to restrict access to admin users only.
    
    Checks if the user is logged in and has admin role.
    Redirects to login page if not authenticated.
    Shows error and redirects to homepage if not admin.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if user is logged in.
        if "user_id" not in session:
            flash("Please log in to access the admin panel.", "warning")
            # Redirect to admin login page with next parameter
            return redirect(url_for("admin.admin_login", next=request.path))
        
        # Check if user has admin role.
        if session.get("user_role") != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("home"))
        
        return f(*args, **kwargs)
    return decorated_function


def login_required(f):
    """Decorator to restrict access to logged-in users only.
    
    Redirects to login page if not authenticated.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function