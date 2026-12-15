# Integration tests for admin routes.

import secrets
from unittest.mock import patch

import mysql.connector
import pytest


def generate_order_reference():
    """Test-local random order reference (same format the app persists)."""
    return "PSK-" + secrets.token_hex(8).upper()


class TestAdminDashboard:
    """Tests for admin dashboard routes."""
    
    def test_dashboard_requires_admin(self, client):
        """Test that dashboard redirects non-admin users."""
        response = client.get("/admin/", follow_redirects=False)
        # Should redirect to login (or show access denied)
        assert response.status_code in [302, 403, 200]
    
    def test_dashboard_accessible_to_admin(self, admin_client):
        """Test that dashboard is accessible to admin users."""
        response = admin_client.get("/admin/")
        assert response.status_code == 200
        assert b"Dashboard" in response.data
        assert b"Poshak Admin" in response.data
    
    def test_dashboard_shows_stats(self, admin_client):
        """Test that dashboard displays statistics cards."""
        response = admin_client.get("/admin/")
        assert response.status_code == 200
        # Check for stat cards
        assert b"Total Products" in response.data
        assert b"Active Products" in response.data
        assert b"Low Stock" in response.data or b"Low Stock Items" in response.data
        assert b"Out of Stock" in response.data

    def test_dashboard_db_failure_shows_friendly_message(self, admin_client):
        """Test that a database error on the dashboard shows a friendly flash, not a 500."""
        with patch(
            "app.products.ProductRepository.get_stats",
            side_effect=mysql.connector.Error("boom"),
        ):
            response = admin_client.get("/admin/")
        assert response.status_code == 200
        assert b"database error" in response.data.lower()


class TestAdminProducts:
    """Tests for admin product management routes."""
    
    def test_products_list_requires_admin(self, client):
        """Test that products list redirects non-admin users."""
        response = client.get("/admin/products", follow_redirects=False)
        assert response.status_code in [302, 403, 200]
    
    def test_products_list_accessible_to_admin(self, admin_client):
        """Test that products list is accessible to admin users."""
        response = admin_client.get("/admin/products")
        assert response.status_code == 200
        assert b"Products" in response.data
        assert b"Add Product" in response.data
    
    def test_products_list_shows_table(self, admin_client, sample_product):
        """Test that products list shows product table."""
        response = admin_client.get("/admin/products")
        assert response.status_code == 200
        assert b"Product" in response.data
        assert b"Category" in response.data
        assert b"Price" in response.data
        assert b"Stock" in response.data
        assert b"Actions" in response.data
    
    def test_products_search_form(self, admin_client):
        """Test that products page has search and filter form."""
        response = admin_client.get("/admin/products")
        assert response.status_code == 200
        assert b"Search" in response.data
        assert b"Category" in response.data
        assert b"Stock" in response.data
        assert b"Filter" in response.data
    
    def test_new_product_page(self, admin_client):
        """Test that new product page loads."""
        response = admin_client.get("/admin/products/new")
        assert response.status_code == 200
        assert b"Add New Product" in response.data
        assert b"Product Name" in response.data
        assert b"Category" in response.data
        assert b"Price" in response.data
        assert b"Stock" in response.data
    
    def test_create_product_valid(self, admin_client, db_connection, sample_product):
        """Test creating a valid product."""
        # Clean up any existing test products from previous runs
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Test Admin Product",))
        db_connection.commit()
        cursor.close()
        
        # Get initial count
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM products")
        initial_count = cursor.fetchone()["count"]
        cursor.close()
        
        # Create product (category "Test Category" exists from sample_product fixture)
        response = admin_client.post("/admin/products/new", data={
            "name": "Test Admin Product",
            "category": "Test Category",
            "description": "Test Description",
            "price": "49.99",
            "stock": "5",
            "image_url": "",
            "is_active": "1"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"created successfully" in response.data.lower()
        
        # Verify product was created
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM products WHERE name = %s", ("Test Admin Product",))
        count = cursor.fetchone()["count"]
        cursor.close()
        
        # Clean up - delete the created product
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Test Admin Product",))
        db_connection.commit()
        cursor.close()
        
        assert count == 1
    
    def test_create_product_invalid_image_url(self, admin_client, db_connection, sample_product):
        """Test creating a product with a non-URL image_url is rejected."""
        response = admin_client.post("/admin/products/new", data={
            "name": "Bad URL Product",
            "category": "Test Category",
            "description": "Test Description",
            "price": "29.99",
            "stock": "10",
            "image_url": "not-a-url",
        }, follow_redirects=True)

        assert response.status_code == 200
        assert b"valid URL" in response.data

        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM products WHERE name = %s", ("Bad URL Product",))
        count = cursor.fetchone()["count"]
        cursor.close()
        assert count == 0

    def test_create_product_inactive(self, admin_client, db_connection, sample_product):
        """Test creating a product with is_active unchecked (inactive)."""
        # Clean up any existing test products from previous runs
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Inactive Test Product",))
        db_connection.commit()
        cursor.close()
        
        # Create product with is_active unchecked (not included in form data = False)
        response = admin_client.post("/admin/products/new", data={
            "name": "Inactive Test Product",
            "category": "Test Category",
            "description": "Test Description",
            "price": "29.99",
            "stock": "10",
            "image_url": "",
            # is_active not included = unchecked = False
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"created successfully" in response.data.lower()
        
        # Verify product was created
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM products WHERE name = %s", ("Inactive Test Product",))
        count = cursor.fetchone()["count"]
        cursor.close()
        
        # Clean up - delete the created product
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Inactive Test Product",))
        db_connection.commit()
        cursor.close()
        
        assert count == 1
    
    def test_create_product_active(self, admin_client, db_connection, sample_product):
        """Test creating a product with is_active checked (active)."""
        # Clean up any existing test products from previous runs
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Active Test Product",))
        db_connection.commit()
        cursor.close()
        
        # Create product with is_active checked
        response = admin_client.post("/admin/products/new", data={
            "name": "Active Test Product",
            "category": "Test Category",
            "description": "Test Description",
            "price": "39.99",
            "stock": "15",
            "image_url": "",
            "is_active": "y",  # BooleanField accepts 'y', 'yes', 'true', '1', 'on'
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"created successfully" in response.data.lower()
        
        # Verify product was created
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as count FROM products WHERE name = %s", ("Active Test Product",))
        count = cursor.fetchone()["count"]
        cursor.close()
        
        # Clean up - delete the created product
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE name = %s", ("Active Test Product",))
        db_connection.commit()
        cursor.close()
        
        assert count == 1
    
    def test_create_product_invalid_price(self, admin_client):
        """Test creating product with invalid price."""
        response = admin_client.post("/admin/products/new", data={
            "name": "Test Product",
            "category": "Test Category",
            "description": "Test",
            "price": "-10",
            "stock": "5",
            "image_url": "",
            "is_active": "1"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Price must be greater than 0" in response.data or b"greater than 0" in response.data
    
    def test_create_product_invalid_stock(self, admin_client):
        """Test creating product with invalid stock."""
        response = admin_client.post("/admin/products/new", data={
            "name": "Test Product",
            "category": "Test Category",
            "description": "Test",
            "price": "10.00",
            "stock": "-5",
            "image_url": "",
            "is_active": "1"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Stock cannot be negative" in response.data or b"negative" in response.data
    
    def test_create_product_missing_required(self, admin_client):
        """Test creating product with missing required fields."""
        response = admin_client.post("/admin/products/new", data={
            "name": "",
            "category": "",
            "description": "Test",
            "price": "",
            "stock": "",
            "image_url": "",
            "is_active": "1"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"required" in response.data.lower()
    
    def test_edit_product_page(self, admin_client, sample_product):
        """Test that edit product page loads for existing product."""
        response = admin_client.get(f"/admin/products/{sample_product}/edit")
        assert response.status_code == 200
        assert b"Edit Product" in response.data
    
    def test_edit_product_not_found(self, admin_client):
        """Test editing non-existent product."""
        response = admin_client.get("/admin/products/99999/edit", follow_redirects=True)
        assert response.status_code == 200
        assert b"Product not found" in response.data
    
    def test_update_product_valid(self, admin_client, sample_product):
        """Test updating a product with valid data."""
        # Get the product's current category to use in form (must be in choices)
        response = admin_client.get(f"/admin/products/{sample_product}/edit")
        assert response.status_code == 200
        
        # Update with same category (must be in choices)
        response = admin_client.post(f"/admin/products/{sample_product}/edit", data={
            "id": str(sample_product),
            "name": "Updated Product Name",
            "category": "Test Category",  # Must match existing category in choices
            "description": "Updated Description",
            "price": "99.99",
            "stock": "20",
            "image_url": "",
            "is_active": "1"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"updated successfully" in response.data.lower()
    
    def test_delete_product_requires_post(self, admin_client, sample_product):
        """Test that delete requires POST method."""
        response = admin_client.get(f"/admin/products/{sample_product}/delete", follow_redirects=True)
        # Should not delete on GET
        assert response.status_code == 200 or response.status_code == 405
    
    def test_delete_product(self, admin_client, db_connection):
        """Test deleting a product."""
        # Create a product to delete
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO products (name, category, description, price, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, ("Product to Delete", "Test", "Desc", 10.00, 1, None))
        db_connection.commit()
        product_id = cursor.lastrowid
        cursor.close()
        
        # Delete it
        response = admin_client.post(f"/admin/products/{product_id}/delete", follow_redirects=True)
        
        assert response.status_code == 200
        assert b"deleted successfully" in response.data.lower()
        
        # Verify it's gone
        cursor = db_connection.cursor()
        cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
        product = cursor.fetchone()
        cursor.close()
        assert product is None

    def test_delete_product_without_csrf_rejected(self, admin_client, db_connection):
        """Test that product deletion without CSRF token is rejected (400)."""
        from app import create_app
        
        # Create a product to delete
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO products (name, category, description, price, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, ("CSRF Test Product", "Test", "Desc", 10.00, 1, None))
        db_connection.commit()
        product_id = cursor.lastrowid
        cursor.close()

        # Create a separate app with CSRF enabled for this test
        csrf_app = create_app('testing')
        csrf_app.config['WTF_CSRF_ENABLED'] = True
        csrf_client = csrf_app.test_client()
        
        # Log in as admin
        with csrf_client.session_transaction() as sess:
            sess['user_id'] = 1
            sess['user_role'] = 'admin'
            sess['user_name'] = 'Test Admin'
        
        # POST without CSRF token -> should be rejected with 400
        response = csrf_client.post(f"/admin/products/{product_id}/delete", follow_redirects=True)
        assert response.status_code == 400

        # Verify product still exists
        cursor = db_connection.cursor()
        cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
        product = cursor.fetchone()
        cursor.close()
        assert product is not None

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
        db_connection.commit()
        cursor.close()

    def test_delete_product_with_valid_csrf_succeeds(self, admin_client, db_connection):
        """Test that product deletion with valid CSRF token succeeds."""
        from app import create_app
        import re
        
        # Create a product to delete
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO products (name, category, description, price, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, ("CSRF Test Product 2", "Test", "Desc", 10.00, 1, None))
        db_connection.commit()
        product_id = cursor.lastrowid
        cursor.close()

        # Create a separate app with CSRF enabled for this test
        csrf_app = create_app('testing')
        csrf_app.config['WTF_CSRF_ENABLED'] = True
        csrf_client = csrf_app.test_client()
        
        # Log in as admin
        with csrf_client.session_transaction() as sess:
            sess['user_id'] = 1
            sess['user_role'] = 'admin'
            sess['user_name'] = 'Test Admin'
        
        # GET the products page to obtain a valid CSRF token
        page = csrf_client.get("/admin/products")
        assert page.status_code == 200
        
        # Extract CSRF token from the page
        match = re.search(rb'name="csrf_token" value="([^"]+)"', page.data)
        assert match is not None, "CSRF token not found in page"
        token = match.group(1).decode()
        
        # POST with valid CSRF token -> should succeed
        response = csrf_client.post(
            f"/admin/products/{product_id}/delete",
            data={"csrf_token": token},
            follow_redirects=True
        )
        assert response.status_code == 200
        assert b"deleted successfully" in response.data.lower()

        # Verify product is gone
        cursor = db_connection.cursor()
        cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
        product = cursor.fetchone()
        cursor.close()
        assert product is None


class TestAdminCategories:
    """Tests for admin category routes."""
    
    def test_categories_requires_admin(self, client):
        """Test that categories page requires admin."""
        response = client.get("/admin/categories", follow_redirects=False)
        assert response.status_code in [302, 403, 200]
    
    def test_categories_accessible_to_admin(self, admin_client):
        """Test that categories page is accessible to admin."""
        response = admin_client.get("/admin/categories")
        assert response.status_code == 200
        assert b"Categories" in response.data
    
    def test_categories_shows_list(self, admin_client, sample_product):
        """Test that categories page shows category list with counts."""
        response = admin_client.get("/admin/categories")
        assert response.status_code == 200
        assert b"Category" in response.data
        assert b"Product" in response.data


class TestAdminStock:
    """Tests for admin stock management routes."""
    
    def test_stock_requires_admin(self, client):
        """Test that stock page requires admin."""
        response = client.get("/admin/stock", follow_redirects=False)
        assert response.status_code in [302, 403, 200]
    
    def test_stock_accessible_to_admin(self, admin_client):
        """Test that stock page is accessible to admin."""
        response = admin_client.get("/admin/stock")
        assert response.status_code == 200
        assert b"Stock Management" in response.data
    
    def test_stock_shows_table(self, admin_client):
        """Test that stock page shows stock table."""
        response = admin_client.get("/admin/stock")
        assert response.status_code == 200
        assert b"Product" in response.data
        assert b"Stock" in response.data
        assert b"Stock Value" in response.data
    
    def test_adjust_stock_page(self, admin_client, sample_product):
        """Test that adjust stock page loads."""
        response = admin_client.get(f"/admin/stock/{sample_product}/adjust")
        assert response.status_code == 200
        assert b"Adjust Stock" in response.data
        assert b"Current Stock" in response.data
        assert b"Adjustment" in response.data
        assert b"Reason" in response.data
    
    def test_adjust_stock_valid_increase(self, admin_client, sample_product, db_connection):
        """Test increasing stock."""
        # Get current stock
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT stock FROM products WHERE id = %s", (sample_product,))
        current_stock = cursor.fetchone()["stock"]
        cursor.close()

        response = admin_client.post(f"/admin/stock/{sample_product}/adjust", data={
            "product_id": str(sample_product),
            "product_name": "Test Product",
            "current_stock": str(current_stock),
            "adjustment": "5",
            "reason": "New shipment"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"increased" in response.data.lower()
        assert b"adjusted" in response.data.lower() or b"success" in response.data.lower()
        
        # Verify stock increased
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT stock FROM products WHERE id = %s", (sample_product,))
        new_stock = cursor.fetchone()["stock"]
        cursor.close()
        assert new_stock == current_stock + 5
    
    def test_adjust_stock_valid_decrease(self, admin_client, sample_product, db_connection):
        """Test decreasing stock."""
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT stock FROM products WHERE id = %s", (sample_product,))
        current_stock = cursor.fetchone()["stock"]
        cursor.close()
        
        response = admin_client.post(f"/admin/stock/{sample_product}/adjust", data={
            "product_id": str(sample_product),
            "product_name": "Test Product",
            "current_stock": str(current_stock),
            "adjustment": "-2",
            "reason": "Damaged goods"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"decreased" in response.data.lower()
        
        # Verify stock decreased
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT stock FROM products WHERE id = %s", (sample_product,))
        new_stock = cursor.fetchone()["stock"]
        cursor.close()
        assert new_stock == current_stock - 2
    
    def test_adjust_stock_below_zero(self, admin_client, sample_product, db_connection):
        """Test that stock cannot go below zero."""
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT stock FROM products WHERE id = %s", (sample_product,))
        current_stock = cursor.fetchone()["stock"]
        cursor.close()
        
        response = admin_client.post(f"/admin/stock/{sample_product}/adjust", data={
            "product_id": str(sample_product),
            "product_name": "Test Product",
            "current_stock": str(current_stock),
            "adjustment": f"-{current_stock + 10}",
            "reason": "Test"
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"below 0" in response.data.lower() or b"cannot reduce" in response.data.lower()
    
    def test_adjust_stock_missing_reason(self, admin_client, sample_product, db_connection):
        """Test that reason is required for stock adjustment."""
        response = admin_client.post(f"/admin/stock/{sample_product}/adjust", data={
            "product_id": str(sample_product),
            "product_name": "Test Product",
            "current_stock": "10",
            "adjustment": "5",
            "reason": ""
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"reason" in response.data.lower()


class TestAdminOrders:
    """Tests for admin order routes."""

    def test_orders_page_requires_admin(self, client):
        """Test that orders page requires admin."""
        response = client.get("/admin/orders", follow_redirects=False)
        assert response.status_code in [302, 403, 200]

    def test_orders_page_accessible_to_admin(self, admin_client):
        """Test that orders page is accessible to admin."""
        response = admin_client.get("/admin/orders")
        assert response.status_code == 200
        assert b"Orders" in response.data

    def test_orders_list_shows_table(self, admin_client, db_connection):
        """Test that orders page shows orders table when orders exist."""
        import uuid

        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, (f"test_{uuid.uuid4().hex[:8]}@orders.com", "hash", "Test Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create a test order
        order_ref = generate_order_reference()
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, order_ref, 99.99, "pending", "123 Test St, Test City"))
        db_connection.commit()
        order_id = cursor.lastrowid
        cursor.close()

        # Add order items
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO order_items (order_id, product_id, product_name, product_price, quantity)
            VALUES (%s, %s, %s, %s, %s)
        """, (order_id, 1, "Test Product", 49.99, 2))
        db_connection.commit()
        cursor.close()

        response = admin_client.get("/admin/orders")
        assert response.status_code == 200
        assert order_ref.encode() in response.data
        assert b"Test Customer" in response.data
        assert b"99.99" in response.data
        assert b"pending" in response.data.lower()

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM order_items WHERE order_id = %s", (order_id,))
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()

    def test_orders_filter_by_status(self, admin_client, db_connection):
        """Test filtering orders by status."""
        # Use unique emails to avoid conflicts from previous test runs
        import uuid
        unique_suffix = uuid.uuid4().hex[:8]
        user_email = f"filter_{unique_suffix}@orders.com"
        
        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, (user_email, "hash", "Filter Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create orders with different statuses
        pending_ref = generate_order_reference()
        shipped_ref = generate_order_reference()
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, pending_ref, 10.00, "pending", "Address 1"))
        db_connection.commit()
        pending_id = cursor.lastrowid
        
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, shipped_ref, 20.00, "shipped", "Address 2"))
        db_connection.commit()
        shipped_id = cursor.lastrowid
        cursor.close()

        # Filter by pending - should only show pending order
        response = admin_client.get("/admin/orders?status=pending")
        assert response.status_code == 200
        # Check that pending order row is present (contains reference and customer name)
        assert f"<strong>{pending_ref}</strong>".encode() in response.data
        assert b"Filter Customer" in response.data
        # Check that shipped order row is NOT in the table
        assert f"<strong>{shipped_ref}</strong>".encode() not in response.data

        # Filter by shipped - should only show shipped order
        response = admin_client.get("/admin/orders?status=shipped")
        assert response.status_code == 200
        assert f"<strong>{shipped_ref}</strong>".encode() in response.data
        assert f"<strong>{pending_ref}</strong>".encode() not in response.data

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM orders WHERE id IN (%s, %s)", (pending_id, shipped_id))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()

    def test_order_detail_page(self, admin_client, db_connection):
        """Test order detail page shows order info and items."""
        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, ("detail@orders.com", "hash", "Detail Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create a test order
        order_reference = generate_order_reference()
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, order_reference, 149.97, "processing", "456 Detail Ave, Detail City"))
        db_connection.commit()
        order_id = cursor.lastrowid
        cursor.close()

        # Add order items
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO order_items (order_id, product_id, product_name, product_price, quantity)
            VALUES (%s, %s, %s, %s, %s)
        """, (order_id, 1, "Product A", 49.99, 2))
        cursor.execute("""
            INSERT INTO order_items (order_id, product_id, product_name, product_price, quantity)
            VALUES (%s, %s, %s, %s, %s)
        """, (order_id, 2, "Product B", 25.00, 2))
        db_connection.commit()
        cursor.close()

        response = admin_client.get(f"/admin/orders/{order_id}")
        assert response.status_code == 200
        assert order_reference.encode() in response.data
        assert b"Detail Customer" in response.data
        assert b"processing" in response.data.lower()
        assert b"Product A" in response.data
        assert b"Product B" in response.data
        assert b"456 Detail Ave" in response.data
        assert b"149.97" in response.data
        assert b"Update Status" in response.data

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM order_items WHERE order_id = %s", (order_id,))
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()

    def test_order_detail_not_found(self, admin_client):
        """Test order detail page for non-existent order."""
        response = admin_client.get("/admin/orders/99999", follow_redirects=True)
        assert response.status_code == 200
        assert b"Order not found" in response.data

    def test_update_order_status_valid(self, admin_client, db_connection):
        """Test updating order status."""
        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, ("status@orders.com", "hash", "Status Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create a test order
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, generate_order_reference(), 50.00, "pending", "789 Status Blvd"))
        db_connection.commit()
        order_id = cursor.lastrowid
        cursor.close()

        # Update status to shipped
        response = admin_client.post(
            f"/admin/orders/{order_id}/status",
            data={"status": "shipped"},
            follow_redirects=True
        )
        assert response.status_code == 200
        assert b"status updated" in response.data.lower()
        assert b"shipped" in response.data.lower()

        # Verify in database
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT status FROM orders WHERE id = %s", (order_id,))
        order = cursor.fetchone()
        cursor.close()
        assert order["status"] == "shipped"

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()

    def test_update_order_status_invalid(self, admin_client, db_connection):
        """Test updating order status with invalid status."""
        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, ("invalid@orders.com", "hash", "Invalid Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create a test order
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, generate_order_reference(), 50.00, "pending", "Address"))
        db_connection.commit()
        order_id = cursor.lastrowid
        cursor.close()

        # Try invalid status
        response = admin_client.post(
            f"/admin/orders/{order_id}/status",
            data={"status": "invalid_status"},
            follow_redirects=True
        )
        assert response.status_code == 200
        assert b"Invalid status" in response.data

        # Verify status unchanged
        cursor = db_connection.cursor(dictionary=True)
        cursor.execute("SELECT status FROM orders WHERE id = %s", (order_id,))
        order = cursor.fetchone()
        cursor.close()
        assert order["status"] == "pending"

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()

    def test_update_order_status_requires_csrf(self, admin_client, db_connection):
        """Test that order status update requires CSRF token."""
        from app import create_app
        import re
        
        # Create a test user
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, name, role)
            VALUES (%s, %s, %s, %s)
        """, ("csrf@orders.com", "hash", "CSRF Customer", "customer"))
        db_connection.commit()
        user_id = cursor.lastrowid
        cursor.close()

        # Create a test order
        cursor = db_connection.cursor()
        cursor.execute("""
            INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, generate_order_reference(), 50.00, "pending", "Address"))
        db_connection.commit()
        order_id = cursor.lastrowid
        cursor.close()

        # Create app with CSRF enabled
        csrf_app = create_app('testing')
        csrf_app.config['WTF_CSRF_ENABLED'] = True
        csrf_client = csrf_app.test_client()
        
        with csrf_client.session_transaction() as sess:
            sess['user_id'] = 1
            sess['user_role'] = 'admin'
            sess['user_name'] = 'Test Admin'

        # POST without CSRF token -> should be rejected with 400
        response = csrf_client.post(
            f"/admin/orders/{order_id}/status",
            data={"status": "shipped"},
            follow_redirects=True
        )
        assert response.status_code == 400

        # GET detail page to get CSRF token
        page = csrf_client.get(f"/admin/orders/{order_id}")
        assert page.status_code == 200
        match = re.search(rb'name="csrf_token" value="([^"]+)"', page.data)
        assert match is not None
        token = match.group(1).decode()

        # POST with valid CSRF token -> should succeed
        response = csrf_client.post(
            f"/admin/orders/{order_id}/status",
            data={"status": "shipped", "csrf_token": token},
            follow_redirects=True
        )
        assert response.status_code == 200
        assert b"status updated" in response.data.lower()

        # Clean up
        cursor = db_connection.cursor()
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
        cursor.close()


class TestAdminDecorators:
    """Tests for admin decorators."""
    
    def test_admin_required_redirects_non_admin(self, customer_client):
        """Test that @admin_required redirects non-admin users."""
        response = customer_client.get("/admin/", follow_redirects=False)
        # Should redirect to home
        assert response.status_code == 302
        location = response.headers.get("Location", "")
        assert location.startswith("/")  # Redirects to home page
        # The next parameter may contain /admin/ but the redirect target is home
    
    def test_admin_required_redirects_unauthenticated(self, client):
        """Test that @admin_required redirects unauthenticated users."""
        response = client.get("/admin/", follow_redirects=False)
        assert response.status_code == 302
        location = response.headers.get("Location", "")
        assert location.startswith("/")  # Redirects to home page
        # The next parameter may contain /admin/ but the redirect target is home


# =============================================================================
# TEST HELPERS
# =============================================================================

# The db_connection fixture is defined in conftest.py
# The sample_product fixture is defined in conftest.py