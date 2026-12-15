
# Flask application factory for Poshak.

from flask import Flask, redirect, render_template, session, url_for
import os
from flask_wtf.csrf import CSRFProtect

from app.admin import admin_bp
from app.auth import auth_bp
from app.customer import customer_bp

from app.admin.utils import get_stock_status, get_stock_status_text
from app.products import ProductRepository

from app.services.exchange import (
    convert_from_inr,
    get_product_price_in_eur,
    get_product_price_in_usd,
)


def create_app(config_name=None) -> Flask:
    """Create and configure the Poshak Flask application."""

    if config_name == "testing":
        app = Flask(__name__)
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        app.secret_key = "test-secret-key"

        app.config["MYSQL_HOST"] = os.getenv("DB_HOST", "localhost")
        app.config["MYSQL_USER"] = os.getenv("DB_USER", "root")
        app.config["MYSQL_PASSWORD"] = os.getenv("DB_PASSWORD", "")
        app.config["MYSQL_DB"] = os.getenv("DB_TEST_NAME", "poshak_test")
        app.config["MYSQL_PORT"] = int(os.getenv("DB_PORT", "3306"))
    else:
        app = Flask(__name__)

        app.secret_key = os.getenv(
            "SECRET_KEY",
            "dev-secret-key-change-in-production"
        )

        app.config["MYSQL_HOST"] = os.getenv("DB_HOST", "localhost")
        app.config["MYSQL_USER"] = os.getenv("DB_USER", "root")
        app.config["MYSQL_PASSWORD"] = os.getenv("DB_PASSWORD", "")
        app.config["MYSQL_DB"] = os.getenv("DB_NAME", "poshak")
        app.config["MYSQL_PORT"] = int(os.getenv("DB_PORT", "3306"))

    # Initialize CSRF protection.
    CSRFProtect(app)

    # Shared product repository.
    repository = ProductRepository()

    # Register application blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)

    # Admin template helpers.
    app.jinja_env.globals["get_stock_status"] = get_stock_status
    app.jinja_env.globals["get_stock_status_text"] = get_stock_status_text

    # Currency display helpers.
    app.jinja_env.globals["get_product_price_in_eur"] = get_product_price_in_eur
    app.jinja_env.globals["get_product_price_in_usd"] = get_product_price_in_usd
    app.jinja_env.globals["convert_from_inr"] = convert_from_inr

    # Pagination helpers.
    app.jinja_env.globals["max"] = max
    app.jinja_env.globals["min"] = min

    # Customer homepage.
    @app.route("/")
    def home():
        """Display the Poshak homepage."""
        all_products = repository.get_all_products()
        return render_template(
            "customer/index.html",
            products=all_products
        )

    # Customer product catalogue.
    @app.route("/products")
    def products():
        """Display all available products."""
        all_products = repository.get_all_products()
        return render_template(
            "customer/products.html",
            products=all_products
        )

    return app
