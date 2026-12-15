# Pytest configuration and shared fixtures for Poshak tests.

import pytest
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from app.db import get_db_connection, get_db_connection_direct


@pytest.fixture(scope="session")
def app():
    """Create application for testing."""
    app = create_app('testing')
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    
    with app.app_context():
        yield app


@pytest.fixture(scope="function")
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture(scope="function")
def db_connection(app):
    """Provide a database connection for testing using test database."""
    with app.app_context():
        conn = get_db_connection()
        conn.autocommit = True
        yield conn
    conn.close()


@pytest.fixture(scope="function")
def admin_client(client):
    """Create a test client logged in as admin."""
    # Since we don't have auth implemented yet, we'll simulate admin session
    with client.session_transaction() as sess:
        sess['user_id'] = 1
        sess['user_role'] = 'admin'
        sess['user_name'] = 'Test Admin'
    return client


@pytest.fixture(scope="function")
def customer_client(client):
    """Create a test client logged in as customer."""
    with client.session_transaction() as sess:
        sess['user_id'] = 2
        sess['user_role'] = 'customer'
        sess['user_name'] = 'Test Customer'
    return client


@pytest.fixture(scope="function")
def sample_product(db_connection):
    """Create a sample product for testing."""
    cursor = db_connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO products (name, category, description, price, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, ("Test Product", "Test Category", "Test Description", 29.99, 10, None))
        db_connection.commit()
        product_id = cursor.lastrowid
        yield product_id
    finally:
        cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
        db_connection.commit()
        cursor.close()


@pytest.fixture(scope="session", autouse=True)
def ensure_test_database(app):
    """Ensure test database and tables exist before running tests."""
    with app.app_context():
        # Get database config from app
        host = app.config['MYSQL_HOST']
        user = app.config['MYSQL_USER']
        password = app.config['MYSQL_PASSWORD']
        database = app.config['MYSQL_DB']
        port = app.config['MYSQL_PORT']
        
        # Connect without database to create it if needed
        conn = get_db_connection_direct(host, user, password, None, port)
        cursor = conn.cursor()
        try:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            conn.commit()
        finally:
            cursor.close()
            conn.close()
        
        # Connect to test database and create tables
        conn = get_db_connection_direct(host, user, password, database, port)
        cursor = conn.cursor()
        try:
            # Create products table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    category VARCHAR(100),
                    description TEXT,
                    price DECIMAL(10,2) NOT NULL,
                    stock INT DEFAULT 0,
                    image_url VARCHAR(500),
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # Create users table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    name VARCHAR(100) NOT NULL,
                    role ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # Create orders table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    order_reference VARCHAR(20) NOT NULL,
                    total_amount DECIMAL(10,2) NOT NULL,
                    status VARCHAR(50) NOT NULL DEFAULT 'pending',
                    shipping_address TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uq_orders_reference (order_reference),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # Create order_items table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS order_items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    order_id INT NOT NULL,
                    product_id INT,
                    product_name VARCHAR(255) NOT NULL,
                    product_description TEXT NULL,
                    product_price DECIMAL(10,2) NOT NULL,
                    quantity INT NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES orders(id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
            conn.commit()
        finally:
            cursor.close()
            conn.close()