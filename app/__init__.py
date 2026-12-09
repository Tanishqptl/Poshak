
# Import Flask components.
from flask import Flask, render_template

# Import the product repository.
from app.products import ProductRepository


def create_app() -> Flask:
    """Create and configure the Poshak Flask application."""

    app = Flask(__name__)

    # Create the product repository.
    repository = ProductRepository()

    # Homepage route.
    @app.route("/")
    def home():
        """Display the Poshak homepage."""
        return render_template("index.html")

    # Product catalogue route.
    @app.route("/products")
    def products():
        """Display all available products."""
        all_products = repository.get_all_products()
        return render_template(
            "products.html",
            products=all_products
        )

    return app
