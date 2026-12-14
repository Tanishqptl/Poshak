# Auth blueprint for Poshak e-commerce application.
# Provides login, registration, and logout functionality.

from flask import Blueprint

# Create the auth blueprint with template folder.
auth_bp = Blueprint("auth", __name__, url_prefix="/auth", template_folder="templates")

# Import routes to register them with the blueprint.
from app.auth import routes  # noqa: F401,E402