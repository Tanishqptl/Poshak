
# Import the database connection function.
from app.db import get_db_connection

# Import type hints.
from typing import Optional


class Product:
    """Represent a product sold on the Poshak website."""

    def __init__(
        self,
        name: str,
        category: str,
        description: str,
        price: float,
        stock: int,
        image_url: Optional[str] = None
    ) -> None:
        """Initialize a product with its details."""
        self.name = name
        self.category = category
        self.description = description
        self.price = price
        self.stock = stock
        self.image_url = image_url


class ProductRepository:
    """Handle product operations in the MySQL database."""

    def add_product(self, product: Product) -> None:
        """Save a new product in the database."""
        connection = get_db_connection()
        cursor = connection.cursor()

        query = """
            INSERT INTO products
            (name, category, description, price, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        values = (
            product.name,
            product.category,
            product.description,
            product.price,
            product.stock,
            product.image_url
        )

        try:
            cursor.execute(query, values)
            connection.commit()
        finally:
            cursor.close()
            connection.close()

    def get_all_products(self) -> list[dict]:
        """Retrieve all products from the database."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute("SELECT * FROM products")
            return cursor.fetchall()
        finally:
            cursor.close()
            connection.close()
