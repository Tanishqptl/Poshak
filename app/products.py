
# Import the database connection function.
from app.db import get_db_connection

# Import type hints.
from typing import Optional

# Import logging for error handling.
import logging
import mysql.connector

logger = logging.getLogger(__name__)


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
        except mysql.connector.Error as e:
            logger.error(f"Database error adding product: {e}")
            connection.rollback()
            raise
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
        except mysql.connector.Error as e:
            logger.error(f"Database error getting products: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_categories(self) -> list[str]:
        """Retrieve all unique categories from the products table."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT DISTINCT category FROM products WHERE category IS NOT NULL AND category != '' ORDER BY category")
            return [row["category"] for row in cursor.fetchall()]
        except mysql.connector.Error as e:
            logger.error(f"Database error getting categories: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_by_id(self, product_id: int) -> dict | None:
        """Retrieve a single product by its ID."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
            return cursor.fetchone()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting product {product_id}: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def update(self, product_id: int, name: str, category: str, description: str, price: float, stock: int, image_url: str | None) -> bool:
        """Update an existing product in the database."""
        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            query = """
                UPDATE products
                SET name = %s, category = %s, description = %s, price = %s, stock = %s, image_url = %s
                WHERE id = %s
            """
            values = (name, category, description, price, stock, image_url, product_id)
            cursor.execute(query, values)
            connection.commit()
            return cursor.rowcount > 0
        except mysql.connector.Error as e:
            logger.error(f"Database error updating product {product_id}: {e}")
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def delete(self, product_id: int) -> bool:
        """Delete a product from the database."""
        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            connection.commit()
            return cursor.rowcount > 0
        except mysql.connector.Error as e:
            logger.error(f"Database error deleting product {product_id}: {e}")
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def get_paginated(self, page: int = 1, per_page: int = 12, search_query: str | None = None, category: str | None = None, stock_filter: str | None = None) -> tuple[list[dict], int]:
        """Retrieve products with pagination, search, and filters."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        try:
            # Build WHERE clause
            where_conditions = []
            params = []
            
            if search_query:
                where_conditions.append("(name LIKE %s OR description LIKE %s OR category LIKE %s)")
                search_term = f"%{search_query}%"
                params.extend([search_term, search_term, search_term])
            
            if category:
                where_conditions.append("category = %s")
                params.append(category)
            
            if stock_filter:
                if stock_filter == "in_stock":
                    where_conditions.append("stock > 0")
                elif stock_filter == "low_stock":
                    where_conditions.append("stock > 0 AND stock < 5")
                elif stock_filter == "out_of_stock":
                    where_conditions.append("stock = 0")
            
            where_clause = "WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            
            # Get total count
            count_query = f"SELECT COUNT(*) as total FROM products {where_clause}"
            cursor.execute(count_query, params)
            total = cursor.fetchone()["total"]
            
            # Get paginated results
            offset = (page - 1) * per_page
            select_query = f"SELECT * FROM products {where_clause} ORDER BY id DESC LIMIT %s OFFSET %s"
            params.extend([per_page, offset])
            cursor.execute(select_query, params)
            products = cursor.fetchall()
            
            return products, total
        except mysql.connector.Error as e:
            logger.error(f"Database error getting paginated products: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_recent(self, limit: int = 5) -> list[dict]:
        """Retrieve the most recently added products."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM products ORDER BY id DESC LIMIT %s", (limit,))
            return cursor.fetchall()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting recent products: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_stats(self) -> dict:
        """Retrieve aggregate product statistics for the dashboard."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            stats: dict = {}
            cursor.execute("SELECT COUNT(*) as count FROM products")
            stats["total_products"] = cursor.fetchone()["count"]
            stats["active_products"] = stats["total_products"]
            cursor.execute("SELECT SUM(price * stock) as value FROM products")
            result = cursor.fetchone()
            stats["total_stock_value"] = result["value"] if result["value"] else 0
            cursor.execute("SELECT COUNT(*) as count FROM products WHERE stock > 0 AND stock < 5")
            stats["low_stock_count"] = cursor.fetchone()["count"]
            cursor.execute("SELECT COUNT(*) as count FROM products WHERE stock = 0")
            stats["out_of_stock_count"] = cursor.fetchone()["count"]
            cursor.execute("SELECT COUNT(DISTINCT category) as count FROM products WHERE category IS NOT NULL AND category != ''")
            stats["total_categories"] = cursor.fetchone()["count"]
            return stats
        except mysql.connector.Error as e:
            logger.error(f"Database error getting product stats: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def list_categories_with_counts(self) -> list[dict]:
        """Retrieve categories with their product counts and total stock."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT
                    category as name,
                    COUNT(*) as product_count,
                    COUNT(*) as active_count,
                    SUM(stock) as total_stock
                FROM products
                WHERE category IS NOT NULL AND category != ''
                GROUP BY category
                ORDER BY category
            """)
            return cursor.fetchall()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting categories with counts: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_stock_levels(self) -> list[dict]:
        """Retrieve stock levels for all products, lowest stock first."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT id, name, category, stock, price,
                       (price * stock) as stock_value
                FROM products
                ORDER BY stock ASC, name
            """)
            return cursor.fetchall()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting stock levels: {e}")
            raise
        finally:
            cursor.close()
            connection.close()


class OrderRepository:
    """Handle order operations in the MySQL database."""

    def get_all_orders(self) -> list[dict]:
        """Retrieve all orders with customer information."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    o.id,
                    o.order_reference,
                    o.user_id,
                    o.total_amount,
                    o.status,
                    o.shipping_address,
                    o.created_at,
                    u.name as customer_name,
                    u.email as customer_email
                FROM orders o
                LEFT JOIN users u ON o.user_id = u.id
                ORDER BY o.created_at DESC
            """)
            return cursor.fetchall()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting orders: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_order_by_id(self, order_id: int) -> dict | None:
        """Retrieve a single order with customer information by its ID."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    o.id,
                    o.order_reference,
                    o.user_id,
                    o.total_amount,
                    o.status,
                    o.shipping_address,
                    o.created_at,
                    u.name as customer_name,
                    u.email as customer_email
                FROM orders o
                LEFT JOIN users u ON o.user_id = u.id
                WHERE o.id = %s
            """, (order_id,))
            return cursor.fetchone()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting order {order_id}: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def get_order_items(self, order_id: int) -> list[dict]:
        """Retrieve all items for a specific order."""
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    oi.id,
                    oi.product_id,
                    oi.product_name,
                    oi.product_description,
                    oi.product_price,
                    oi.quantity,
                    (oi.product_price * oi.quantity) as subtotal
                FROM order_items oi
                WHERE oi.order_id = %s
                ORDER BY oi.id
            """, (order_id,))
            return cursor.fetchall()
        except mysql.connector.Error as e:
            logger.error(f"Database error getting items for order {order_id}: {e}")
            raise
        finally:
            cursor.close()
            connection.close()

    def update_order_status(self, order_id: int, status: str) -> bool:
        """Update the status of an order."""
        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            cursor.execute("UPDATE orders SET status = %s WHERE id = %s", (status, order_id))
            connection.commit()
            return cursor.rowcount > 0
        except mysql.connector.Error as e:
            logger.error(f"Database error updating order {order_id} status: {e}")
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()
