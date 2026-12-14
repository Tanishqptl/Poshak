
# Import Flask components.
from flask import Flask, render_template
import os
from flask_wtf.csrf import CSRFProtect

# Import the product repository.
from app.products import ProductRepository

# Import admin blueprint.
from app.admin import admin_bp

# Import auth blueprint.
from app.auth import auth_bp

# Import customer blueprint.
from app.customer import customer_bp

# Import admin utilities for template globals.
from app.admin.utils import get_stock_status, get_stock_status_text

# Import Frankfurter currency helpers for template globals (display only).
from app.services.exchange import (
    convert_from_inr,
    get_product_price_in_eur,
    get_product_price_in_usd,
)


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

    # Create the product repository.
    repository = ProductRepository()

    # Initialize CSRF protection (disabled in testing via config)
    csrf = CSRFProtect(app)

    # Register auth blueprint.
    app.register_blueprint(auth_bp)

    # Register customer blueprint.
    app.register_blueprint(customer_bp)

    # Register admin blueprint.
    app.register_blueprint(admin_bp)

    # Add template globals for admin utilities.
    app.jinja_env.globals["get_stock_status"] = get_stock_status
    app.jinja_env.globals["get_stock_status_text"] = get_stock_status_text

    # Currency display helpers (INR is stored/charged; EUR/USD are reference only).
    app.jinja_env.globals["get_product_price_in_eur"] = get_product_price_in_eur
    app.jinja_env.globals["get_product_price_in_usd"] = get_product_price_in_usd
    app.jinja_env.globals["convert_from_inr"] = convert_from_inr

    # Pagination helpers used by admin list templates.
    app.jinja_env.globals["max"] = max
    app.jinja_env.globals["min"] = min

    # Homepage route.
    @app.route("/")
    def home():
        """Display the Poshak homepage."""
        all_products = repository.get_all_products()
        return render_template("customer/index.html", products=all_products)

    # Product catalogue route.
    @app.route("/products")
    def products():
        """Display all available products."""
        all_products = repository.get_all_products()
        return render_template(
            "customer/products.html",
            products=all_products
        )

    return app
