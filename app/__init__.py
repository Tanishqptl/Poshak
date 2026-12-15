
# Import Flask components.
from flask import Flask, redirect, session, url_for
import os
from flask_wtf.csrf import CSRFProtect

# Import admin blueprint.
from app.admin import admin_bp

# Import auth blueprint.
from app.auth import auth_bp

# Import admin utilities for template globals.
from app.admin.utils import get_stock_status, get_stock_status_text


def create_app(config_name=None) -> Flask:
    """Create and configure the Poshak Flask application."""
    
    # Configuration mapping
    if config_name == 'testing':
        app = Flask(__name__)
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.secret_key = 'test-secret-key'
        # Test database configuration - uses separate database
        app.config['MYSQL_HOST'] = os.getenv("DB_HOST", "localhost")
        app.config['MYSQL_USER'] = os.getenv("DB_USER", "root")
        app.config['MYSQL_PASSWORD'] = os.getenv("DB_PASSWORD", "")
        app.config['MYSQL_DB'] = os.getenv("DB_TEST_NAME", "poshak_test")
        app.config['MYSQL_PORT'] = int(os.getenv("DB_PORT", "3306"))
    else:
        app = Flask(__name__)
        
        # Set secret key for sessions (from env or default for development).
        app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
        
        # Database configuration from environment
        app.config['MYSQL_HOST'] = os.getenv("DB_HOST", "localhost")
        app.config['MYSQL_USER'] = os.getenv("DB_USER", "root")
        app.config['MYSQL_PASSWORD'] = os.getenv("DB_PASSWORD", "")
        app.config['MYSQL_DB'] = os.getenv("DB_NAME", "poshak")
        app.config['MYSQL_PORT'] = int(os.getenv("DB_PORT", "3306"))

    # Initialize CSRF protection (disabled in testing via config)
    csrf = CSRFProtect(app)

    # Register auth blueprint.
    app.register_blueprint(auth_bp)

    # Register admin blueprint.
    app.register_blueprint(admin_bp)

    # Add template globals for admin utilities.
    app.jinja_env.globals["get_stock_status"] = get_stock_status
    app.jinja_env.globals["get_stock_status_text"] = get_stock_status_text

    # Pagination helpers used by admin list templates.
    app.jinja_env.globals["max"] = max
    app.jinja_env.globals["min"] = min

    # Homepage route: this is an admin-only application, so send
    # visitors to the admin login (or dashboard when signed in).
    @app.route("/")
    def home():
        """Redirect to the admin dashboard or admin login."""
        if session.get("user_role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("admin.admin_login"))

    return app
