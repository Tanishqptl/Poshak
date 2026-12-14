# Integration tests for auth routes.

import re
from urllib import response

import pytest
from werkzeug.security import generate_password_hash

from tests.conftest import db_connection


@pytest.fixture
def clean_users(db_connection):
    """Clean up test users before and after each test."""
    cursor = db_connection.cursor()
    try:
        # Clean up before test
        cursor.execute("DELETE FROM users WHERE email LIKE '%@test.com'")
        db_connection.commit()
        yield
        # Clean up after test
        cursor.execute("DELETE FROM users WHERE email LIKE '%@test.com'")
        db_connection.commit()
    finally:
        cursor.close()


class TestAuthRoutes:
    """Tests for auth routes."""

    def test_login_page_accessible(self, client):
        """Test that login page is accessible."""
        response = client.get("/auth/login")
        assert response.status_code == 200
        assert b"Log In" in response.data
        assert b"Email" in response.data
        assert b"Password" in response.data

    def test_register_page_accessible(self, client):
        """Test that register page is accessible."""
        response = client.get("/auth/register")
        assert response.status_code == 200
        assert b"Create Account" in response.data
        assert b"Full Name" in response.data
        assert b"Confirm Password" in response.data

    def test_login_redirects_authenticated_user(self, admin_client):
        """Test that logged-in users are redirected from login page."""
        response = admin_client.get("/auth/login", follow_redirects=True)
        assert response.status_code == 200
        # Should redirect to home (or admin dashboard for admins)
        assert b"Welcome" in response.data or b"Dashboard" in response.data

    def test_register_redirects_authenticated_user(self, admin_client):
        """Test that logged-in users are redirected from register page."""
        response = admin_client.get("/auth/register", follow_redirects=True)
        assert response.status_code == 200
        assert b"Welcome" in response.data or b"Dashboard" in response.data

    def test_login_invalid_credentials(self, client, clean_users):
        """Test login with invalid credentials."""
        response = client.post("/auth/login", data={
            "email": "nonexistent@test.com",
            "password": "wrongpassword",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Invalid email or password" in response.data

    def test_login_valid_customer(self, client, db_connection, clean_users):
        """Test login with valid customer credentials."""
        # Create a test customer
        password_hash = generate_password_hash("testpassword123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("customer@test.com", password_hash, "Test Customer", "customer")
            )
            db_connection.commit()
        finally:
            cursor.close()
        
        response = client.post("/auth/login", data={
            "email": "customer@test.com",
            "password": "testpassword123",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Welcome back" in response.data
        assert b"Test Customer" in response.data

    def test_login_valid_admin_redirects_to_dashboard(self, client, db_connection, clean_users):
        """Test admin login redirects to admin dashboard via /admin/login."""
        # Create a test admin
        password_hash = generate_password_hash("adminpassword123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("admin@test.com", password_hash, "Test Admin", "admin")
            )
            db_connection.commit()
        finally:
            cursor.close()
        
        response = client.post("/admin/login", data={
            "email": "admin@test.com",
            "password": "adminpassword123",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Dashboard" in response.data
        assert b"Welcome back" in response.data

    def test_admin_cannot_use_customer_login(self, client, db_connection, clean_users):
        """Test that an admin account is rejected at /auth/login (customer login page)."""
        # Create a test admin
        password_hash = generate_password_hash("adminpassword123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("admin2@test.com", password_hash, "Test Admin 2", "admin")
            )
            db_connection.commit()
        finally:
            cursor.close()

        response = client.post("/auth/login", data={
            "email": "admin2@test.com",
            "password": "adminpassword123",
        }, follow_redirects=True)

        # Admin should be rejected with a clear message
        assert response.status_code == 200
        assert b"Please use the admin login page." in response.data

        # Admin must NOT receive an authenticated session via /auth/login
        response = client.get("/admin/", follow_redirects=False)
        assert response.status_code == 302

    def test_register_valid_customer(self, client, db_connection, clean_users):
        """Test customer registration."""
        response = client.post("/auth/register", data={
            "name": "New Customer",
            "email": "newcustomer@test.com",
            "password": "password123",
            "confirm_password": "password123",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Account created successfully" in response.data
        assert b"Log In" in response.data
        
        # Verify user was created as customer
        cursor = db_connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM users WHERE email = %s", ("newcustomer@test.com",))
            user = cursor.fetchone()
            assert user is not None
            assert user["role"] == "customer"
            assert user["name"] == "New Customer"
        finally:
            cursor.close()

    def test_register_duplicate_email(self, client, db_connection, clean_users):
        """Test registration with duplicate email fails."""
        # Create existing user
        password_hash = generate_password_hash("password123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("existing@test.com", password_hash, "Existing User", "customer")
            )
            db_connection.commit()
        finally:
            cursor.close()
        
        response = client.post("/auth/register", data={
            "name": "Another User",
            "email": "existing@test.com",
            "password": "password123",
            "confirm_password": "password123",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"already registered" in response.data.lower()

    def test_register_password_mismatch(self, client, clean_users):
        """Test registration with mismatched passwords fails."""
        response = client.post("/auth/register", data={
            "name": "Test User",
            "email": "test@test.com",
            "password": "password123",
            "confirm_password": "different123",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Passwords must match" in response.data

    def test_register_short_password(self, client, clean_users):
        """Test registration with short password fails."""
        response = client.post("/auth/register", data={
            "name": "Test User",
            "email": "test@test.com",
            "password": "short",
            "confirm_password": "short",
        }, follow_redirects=True)
        
        assert response.status_code == 200
        assert b"at least 8 characters" in response.data

    def test_logout(self, admin_client):
        """Test logout functionality."""
        response = admin_client.post("/auth/logout", follow_redirects=True)
        
        assert response.status_code == 200
        assert b"Goodbye" in response.data
        assert b"logged out" in response.data.lower()
        
        # Verify session is cleared
        response = admin_client.get("/admin/")
        assert response.status_code == 302 or b"Log In" in response.data

    def test_customer_cannot_use_admin_login(self, client, db_connection, clean_users):
        """Test that a customer account is rejected at /admin/login."""
        password_hash = generate_password_hash("testpassword123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("customer@test.com", password_hash, "Test Customer", "customer")
            )
            db_connection.commit()
        finally:
            cursor.close()

        response = client.post("/admin/login", data={
            "email": "customer@test.com",
            "password": "testpassword123",
        }, follow_redirects=True)

        assert response.status_code == 200
        assert b"Access denied. Admin accounts only." in response.data

        # Session must not be an admin session
        response = client.get("/admin/", follow_redirects=False)
        assert response.status_code == 302

    def test_admin_login_page_accessible(self, client):
        """Test that the admin login page is accessible and shows the form."""
        response = client.get("/admin/login")
        assert response.status_code == 200
        assert b"Admin Login" in response.data
        assert b'action="/admin/login"' in response.data
        assert b'type="submit"' in response.data

    def test_logout_requires_csrf_token(self):
        """Test that POST /auth/logout without a CSRF token is rejected (400)
        and with a valid token succeeds (302), with CSRF enforcement enabled."""
        from app import create_app

        csrf_app = create_app('testing')
        csrf_app.config['WTF_CSRF_ENABLED'] = True
        csrf_client = csrf_app.test_client()
        with csrf_client.session_transaction() as sess:
            sess['user_id'] = 1
            sess['user_role'] = 'admin'
            sess['user_name'] = 'Test Admin'

        # Without token -> 400
        response = csrf_client.post("/auth/logout")
        assert response.status_code == 400

        # Obtain a valid token from a page that renders the logout form
        page = csrf_client.get("/admin/")
        assert page.status_code == 200
        match = re.search(rb'name="csrf_token" value="([^"]+)"', page.data)
        assert match is not None
        token = match.group(1).decode()

        # With token -> redirect to home
        response = csrf_client.post("/auth/logout", data={"csrf_token": token})
        assert response.status_code == 302

    def test_login_preserves_next_parameter(self, client, db_connection, clean_users):
        """Test login redirects to next parameter."""
        # Create a test customer
        password_hash = generate_password_hash("testpassword123")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("customer2@test.com", password_hash, "Test Customer 2", "customer")
            )
            db_connection.commit()
        finally:
            cursor.close()
        
        response = client.post("/auth/login?next=/admin/products", data={
            "email": "customer2@test.com",
            "password": "testpassword123",
        }, follow_redirects=True)
        
        # Customer should be redirected to home (not admin) since they're not admin
        assert response.status_code == 200
        assert b"Welcome back" in response.data

    def test_cart_removed_deleted_product_no_crash(self, client, db_connection, clean_users):
        """Test that cart page does not crash when a product was deleted from the database.

        Regression test for RuntimeError: dictionary changed size during iteration.
        """
        # Insert a test product directly into the products table
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO products (name, category, description, price, stock, image_url) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("Test Product", "Test Category", "A test product", 19.99, 10, None),
            )
            db_connection.commit()
            product_id = cursor.lastrowid
        finally:
            cursor.close()

        # Add the product to the cart via session
        with client.session_transaction() as sess:
            sess["cart"] = {str(product_id): 2}

        # Delete the product directly from the database (simulating admin deletion)
        cursor = db_connection.cursor()
        try:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            db_connection.commit()
        finally:
            cursor.close()

        # Reload the cart page — should not crash
        response = client.get("/customer/cart")
        assert response.status_code == 200

        # The deleted product should not appear in the cart
        assert b"Test Product" not in response.data

        # Clean up the cart
        with client.session_transaction() as sess:
            sess.pop("cart", None)

    def test_checkout_page_get_with_empty_cart(self, client, db_connection, clean_users):
        """Test that checkout page loads with empty cart."""
        response = client.get("/customer/checkout", follow_redirects=True)
        assert response.status_code == 200
        assert b"Your cart is empty" in response.data

    def test_checkout_page_get_with_cart(self, client, db_connection, clean_users):
        """Test that checkout page loads with items in cart."""
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO products (name, category, description, price, stock, image_url) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("Test Product", "Test Category", "A test product", 9.99, 5, None),
            )
            db_connection.commit()
            product_id = cursor.lastrowid
        finally:
            cursor.close()

        with client.session_transaction() as sess:
            sess["cart"] = {str(product_id): 1}

        response = client.get("/customer/checkout", follow_redirects=True)
        assert response.status_code == 200
        assert b"Test Product" in response.data

        cursor = db_connection.cursor()
        try:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            db_connection.commit()
        finally:
            cursor.close()

        with client.session_transaction() as sess:
            sess.pop("cart", None)

    def test_checkout_page_post_success(self, client, db_connection, clean_users):
        """Test that checkout POST successfully places an order.

        orders.user_id is NOT NULL, so the customer must be logged in.
        """
        import uuid

        unique_email = f"checkout_{uuid.uuid4().hex[:8]}@test.com"
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO products (name, category, description, price, stock, image_url) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("Order Test Product", "Test Category", "Product for order test", 12.50, 5, None),
            )
            db_connection.commit()
            product_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                (unique_email, "hash", "Test Customer", "customer"),
            )
            db_connection.commit()
            user_id = cursor.lastrowid
        finally:
            cursor.close()

        with client.session_transaction() as sess:
            sess["cart"] = {str(product_id): 2}
            sess["user_id"] = user_id
            sess["user_name"] = "Test Customer"
            sess["user_email"] = unique_email
            sess["user_role"] = "customer"

        response = client.post(
            "/customer/checkout",
            data={
                "name": "Test Customer",
                "email": unique_email,
                "address": "123 Test Street",
            },
            follow_redirects=True,
        )

        assert response.status_code == 200
        assert b"PSK-" in response.data
        assert b"Cash on Delivery" in response.data

        # Order and items persisted with correct total/status/address
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "SELECT id, total_amount, status, shipping_address, order_reference FROM orders WHERE user_id = %s",
                (user_id,),
            )
            order = cursor.fetchone()
            assert order is not None
            order_id = order[0]
            assert float(order[1]) == 25.00
            assert order[2] == "pending"
            assert order[3] == "123 Test Street"
            assert order[4].encode() in response.data

            cursor.execute(
                "SELECT product_name, quantity FROM order_items WHERE order_id = %s",
                (order_id,),
            )
            items = cursor.fetchall()
            assert len(items) == 1
            assert items[0][0] == "Order Test Product"

            cursor.execute("DELETE FROM order_items WHERE order_id = %s", (order_id,))
            cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            db_connection.commit()
        finally:
            cursor.close()

        with client.session_transaction() as sess:
            sess.pop("cart", None)
            sess.pop("user_id", None)
            sess.pop("user_name", None)
            sess.pop("user_email", None)
            sess.pop("user_role", None)

    def test_product_detail_page_accessible(self, client, db_connection, clean_users):
        """Test that product detail page loads for an existing product."""
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO products (name, category, description, price, stock, image_url) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("Test Product", "Test Category", "A test product description", 29.99, 5, None),
            )
            db_connection.commit()
            product_id = cursor.lastrowid
        finally:
            cursor.close()

        response = client.get(f"/customer/products/{product_id}")
        assert response.status_code == 200
        assert b"Test Product" in response.data
        assert b"Test Category" in response.data
        assert b"A test product description" in response.data
        assert b"29.99" in response.data
        assert b"5" in response.data

        # Clean up
        cursor = db_connection.cursor()
        try:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            db_connection.commit()
        finally:
            cursor.close()

    def test_product_detail_deleted_product_redirects(self, client, db_connection, clean_users):
        """Test that product detail page redirects for a non-existent product."""
        response = client.get("/customer/products/999999", follow_redirects=True)
        assert response.status_code == 200
        assert b"Product not found" in response.data

    def test_product_detail_add_to_cart_button(self, client, db_connection, clean_users):
        """Test that product detail page shows Add to Cart button for in-stock product."""
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO products (name, category, description, price, stock, image_url) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("In Stock Product", "Test Category", "Available product", 15.50, 3, None),
            )
            db_connection.commit()
            product_id = cursor.lastrowid
        finally:
            cursor.close()

        response = client.get(f"/customer/products/{product_id}")
        assert response.status_code == 200
        assert b"Add to Cart" in response.data
        assert b"In Stock Product" in response.data

        # Clean up
        cursor = db_connection.cursor()
        try:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            db_connection.commit()
        finally:
            cursor.close()


class TestAuthForms:
    """Tests for auth forms."""

    def test_login_form_validation(self, app):
        """Test login form validation."""
        from app.auth.forms import LoginForm
        with app.test_request_context():
            form = LoginForm(data={
                "email": "invalid-email",
                "password": "password",
            })
            assert form.validate() is False
            assert len(form.email.errors) > 0

    def test_register_form_validation(self, app):
        """Test register form validation."""
        from app.auth.forms import RegisterForm
        with app.test_request_context():
            form = RegisterForm(data={
                "name": "Test User",
                "email": "test@test.com",
                "password": "password123",
                "confirm_password": "password123",
            })
            assert form.validate() is True

    def test_register_form_invalid_email(self, app):
        """Test register form rejects invalid email."""
        from app.auth.forms import RegisterForm
        with app.test_request_context():
            form = RegisterForm(data={
                "name": "Test User",
                "email": "invalid-email",
                "password": "password123",
                "confirm_password": "password123",
            })
            assert form.validate() is False
            assert len(form.email.errors) > 0

    def test_register_form_short_name(self, app):
        """Test register form rejects short name."""
        from app.auth.forms import RegisterForm
        with app.test_request_context():
            form = RegisterForm(data={
                "name": "A",
                "email": "test@test.com",
                "password": "password123",
                "confirm_password": "password123",
            })
            assert form.validate() is False
            assert len(form.name.errors) > 0
class TestCustomerSupportRoutes:
    """Tests for customer support chat route."""

    def test_support_endpoint_empty_message(self, client):
        """Test that empty message returns 400."""
        response = client.post(
            "/customer/support",
            json={"message": ""},
            content_type="application/json",
        )
        assert response.status_code == 400
        assert b"Message is required" in response.data

    def test_support_endpoint_no_message(self, client):
        """Test that missing message field returns 400."""
        response = client.post(
            "/customer/support",
            json={},
            content_type="application/json",
        )
        assert response.status_code == 400
        assert b"Message is required" in response.data

    def test_support_endpoint_message_too_long(self, client):
        """Test that message over 1000 characters returns 400."""
        response = client.post(
            "/customer/support",
            json={"message": "x" * 1001},
            content_type="application/json",
        )
        assert response.status_code == 400
        assert b"too long" in response.data

    def test_support_endpoint_valid_message_no_api_key(self, monkeypatch, client):
        """Test support endpoint with no GEMINI_API_KEY returns fallback."""
        import app.services.gemini as gemini_mod
        monkeypatch.setenv("GEMINI_API_KEY", "")
        gemini_mod._cache["responses"] = {}
        response = client.post(
            "/customer/support",
            json={"message": "How do I track my order?"},
            content_type="application/json",
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "response" in data
        assert len(data["response"]) > 0

    def test_support_endpoint_with_api_key_mocked(self, monkeypatch, client):
        """Test support endpoint with mocked Gemini API response."""
        import app.services.gemini as gemini_mod

        gemini_mod._cache["responses"] = {}

        def mock_call(messages):
            return "Hello! I can help you with Poshak orders and delivery."

        monkeypatch.setattr(gemini_mod, "_call_gemini", mock_call)
        monkeypatch.setenv("GEMINI_API_KEY", "sk-test-key-12345")

        response = client.post(
            "/customer/support",
            json={"message": "How do I place an order?"},
            content_type="application/json",
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "response" in data
        assert data["response"] == "Hello! I can help you with Poshak orders and delivery."

    def test_support_endpoint_api_error(self, monkeypatch, client):
        """Test support endpoint when Gemini API returns error."""
        import app.services.gemini as gemini_mod

        gemini_mod._cache["responses"] = {}

        monkeypatch.setattr(gemini_mod, "_call_gemini", lambda m: None)
        monkeypatch.setenv("GEMINI_API_KEY", "sk-test-key-12345")

        response = client.post(
            "/customer/support",
            json={"message": "How do I track my order?"},
            content_type="application/json",
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "response" in data
        assert len(data["response"]) > 0

    def test_is_available_false_without_key(self, monkeypatch):
        """Test is_available() returns False without API key."""
        import app.services.gemini as gemini_mod
        monkeypatch.setenv("GEMINI_API_KEY", "")
        assert gemini_mod.is_available() is False

    def test_is_available_true_with_key(self, monkeypatch):
        """Test is_available() returns True with API key."""
        import app.services.gemini as gemini_mod
        monkeypatch.setenv("GEMINI_API_KEY", "sk-test-key-12345")
        assert gemini_mod.is_available() is True

    def test_get_support_response_never_invents_prices(self, monkeypatch):
        """Test that get_support_response never invents product prices."""
        import app.services.gemini as gemini_mod
        import re

        gemini_mod._cache["responses"] = {}
        monkeypatch.setattr(gemini_mod, "_call_gemini", lambda m: None)
        monkeypatch.setenv("GEMINI_API_KEY", "sk-test-key-12345")

        response = gemini_mod.get_support_response("What is the price of the red dress?")
        assert response is not None
        assert not re.search(r"\d+(\.\d{2})?", response)