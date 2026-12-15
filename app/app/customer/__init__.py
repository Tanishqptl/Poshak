# Customer blueprint for Poshak e-commerce application.
# Provides customer-facing functionality: homepage, product catalogue, product details, cart, checkout, orders.

from flask import Blueprint

# Create the customer blueprint with template folder.
customer_bp = Blueprint("customer", __name__, template_folder="templates")

# Import routes to register them with the blueprint.
from app.customer import routes  # noqa: F401,E402
