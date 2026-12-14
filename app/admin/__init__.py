# Admin module for Poshak e-commerce application.
# Provides administrative functionality for managing products, categories, orders, and stock.

from flask import Blueprint

# Create the admin blueprint with template folder.
admin_bp = Blueprint("admin", __name__, url_prefix="/admin", template_folder="templates")

# Import routes to register them with the blueprint.
from app.admin import routes  # noqa: F401,E402