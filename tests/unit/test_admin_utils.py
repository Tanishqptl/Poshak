# Unit tests for admin module utilities and forms.

import pytest
from werkzeug.datastructures import MultiDict
from app.admin.utils import get_stock_status, get_stock_status_text, format_currency, is_admin
from app.admin.forms import ProductForm, CategoryForm, StockAdjustmentForm, SearchForm


class TestAdminUtils:
    """Tests for admin utility functions."""
    
    def test_get_stock_status_out_of_stock(self):
        """Test stock status for out of stock."""
        assert get_stock_status(0) == "bg-danger"
    
    def test_get_stock_status_low_stock(self):
        """Test stock status for low stock."""
        assert get_stock_status(1) == "bg-warning text-dark"
        assert get_stock_status(4) == "bg-warning text-dark"
    
    def test_get_stock_status_in_stock(self):
        """Test stock status for in stock."""
        assert get_stock_status(5) == "bg-success"
        assert get_stock_status(10) == "bg-success"
        assert get_stock_status(100) == "bg-success"
    
    def test_get_stock_status_text_out_of_stock(self):
        """Test stock status text for out of stock."""
        assert get_stock_status_text(0) == "Out of Stock"
    
    def test_get_stock_status_text_low_stock(self):
        """Test stock status text for low stock."""
        assert get_stock_status_text(1) == "Low Stock (1)"
        assert get_stock_status_text(4) == "Low Stock (4)"
    
    def test_get_stock_status_text_in_stock(self):
        """Test stock status text for in stock."""
        assert get_stock_status_text(5) == "In Stock (5)"
        assert get_stock_status_text(10) == "In Stock (10)"
    
    def test_format_currency_none(self):
        """Test formatting None amount."""
        assert format_currency(None) == "€0.00"
    
    def test_format_currency_zero(self):
        """Test formatting zero amount."""
        assert format_currency(0) == "€0.00"
    
    def test_format_currency_positive(self):
        """Test formatting positive amount."""
        assert format_currency(10) == "€10.00"
        assert format_currency(10.5) == "€10.50"
        assert format_currency(1000) == "€1,000.00"
        assert format_currency(1234.56) == "€1,234.56"
    
    def test_format_currency_negative(self):
        """Test formatting negative amount."""
        assert format_currency(-10) == "€-10.00"
    
    def test_is_admin_true(self, app):
        """Test is_admin returns True for admin user."""
        with app.test_request_context():
            from flask import session
            session['user_role'] = 'admin'
            assert is_admin() is True
    
    def test_is_admin_false_customer(self, app):
        """Test is_admin returns False for customer user."""
        with app.test_request_context():
            from flask import session
            session['user_role'] = 'customer'
            assert is_admin() is False
    
    def test_is_admin_false_no_role(self, app):
        """Test is_admin returns False when no role set."""
        with app.test_request_context():
            from flask import session
            assert is_admin() is False


class TestProductForm:
    """Tests for ProductForm validation."""
    
    def test_valid_product_form(self, app):
        """Test valid product form passes validation."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "Test Description",
                "price": "29.99",
                "stock": "10",
                "image_url": "https://example.com/image.jpg",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is True
    
    def test_valid_product_form_minimal(self, app):
        """Test product form with only required fields."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "",
                "price": "10.00",
                "stock": "0",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is True
    
    def test_invalid_missing_name(self, app):
        """Test product form fails with missing name."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "",
                "category": "Test Category",
                "description": "Test",
                "price": "10.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.name.errors) > 0
    
    def test_invalid_missing_category(self, app):
        """Test product form fails with missing category."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "",
                "description": "Test",
                "price": "10.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.category.errors) > 0
    
    def test_invalid_negative_price(self, app):
        """Test product form fails with negative price."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "Test",
                "price": "-5.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.price.errors) > 0
    
    def test_invalid_zero_price(self, app):
        """Test product form fails with zero price."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "Test",
                "price": "0.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.price.errors) > 0
    
    def test_invalid_negative_stock(self, app):
        """Test product form fails with negative stock."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "Test",
                "price": "10.00",
                "stock": "-1",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.stock.errors) > 0
    
    def test_invalid_long_name(self, app):
        """Test product form fails with name too long."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "x" * 256,  # Max is 255
                "category": "Test Category",
                "description": "Test",
                "price": "10.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.name.errors) > 0
    
    def test_invalid_long_description(self, app):
        """Test product form fails with description too long."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "x" * 2001,  # Max is 2000
                "price": "10.00",
                "stock": "10",
                "image_url": "",
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.description.errors) > 0
    
    def test_invalid_long_image_url(self, app):
        """Test product form fails with image URL too long."""
        with app.test_request_context():
            formdata = MultiDict({
                "name": "Test Product",
                "category": "Test Category",
                "description": "Test",
                "price": "10.00",
                "stock": "10",
                "image_url": "x" * 501,  # Max is 500
                "is_active": "1"
            })
            form = ProductForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "Select Category"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.image_url.errors) > 0


class TestCategoryForm:
    """Tests for CategoryForm validation."""
    
    def test_valid_category_form(self, app):
        """Test valid category form passes validation."""
        with app.test_request_context():
            form = CategoryForm(data={
                "name": "Test Category",
                "description": "Test Description",
                "image_url": "https://example.com/image.jpg",
                "is_active": 1
            })
            assert form.validate() is True
    
    def test_invalid_missing_name(self, app):
        """Test category form fails with missing name."""
        with app.test_request_context():
            form = CategoryForm(data={
                "name": "",
                "description": "Test",
                "image_url": "",
                "is_active": 1
            })
            assert form.validate() is False
            assert len(form.name.errors) > 0
    
    def test_invalid_long_name(self, app):
        """Test category form fails with name too long."""
        with app.test_request_context():
            form = CategoryForm(data={
                "name": "x" * 101,  # Max is 100
                "description": "Test",
                "image_url": "",
                "is_active": 1
            })
            assert form.validate() is False
            assert len(form.name.errors) > 0


class TestStockAdjustmentForm:
    """Tests for StockAdjustmentForm validation."""
    
    def test_valid_adjustment_positive(self, app):
        """Test valid positive stock adjustment."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": 5,
                "reason": "New shipment"
            })
            assert form.validate() is True
    
    def test_valid_adjustment_negative(self, app):
        """Test valid negative stock adjustment."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": -3,
                "reason": "Damaged goods"
            })
            assert form.validate() is True
    
    def test_invalid_missing_adjustment(self, app):
        """Test adjustment form fails with missing adjustment."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": "",
                "reason": "Test"
            })
            assert form.validate() is False
            assert len(form.adjustment.errors) > 0
    
    def test_invalid_missing_reason(self, app):
        """Test adjustment form fails with missing reason."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": 5,
                "reason": ""
            })
            assert form.validate() is False
            assert len(form.reason.errors) > 0
    
    def test_invalid_adjustment_too_large(self, app):
        """Test adjustment form fails with adjustment too large."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": 10000,  # Max is 9999
                "reason": "Test"
            })
            assert form.validate() is False
            assert len(form.adjustment.errors) > 0
    
    def test_invalid_adjustment_too_small(self, app):
        """Test adjustment form fails with adjustment too small."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": -10000,  # Min is -9999
                "reason": "Test"
            })
            assert form.validate() is False
            assert len(form.adjustment.errors) > 0
    
    def test_invalid_long_reason(self, app):
        """Test adjustment form fails with reason too long."""
        with app.test_request_context():
            form = StockAdjustmentForm(data={
                "product_id": "1",
                "product_name": "Test Product",
                "current_stock": 10,
                "adjustment": 5,
                "reason": "x" * 256  # Max is 255
            })
            assert form.validate() is False
            assert len(form.reason.errors) > 0


class TestSearchForm:
    """Tests for SearchForm validation."""
    
    def test_valid_empty_search(self, app):
        """Test empty search form is valid."""
        with app.test_request_context():
            formdata = MultiDict({
                "query": "",
                "category": "",
                "status": "",
                "stock_filter": ""
            })
            form = SearchForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "All Categories"), ("Test Category", "Test Category")]
            assert form.validate() is True
    
    def test_valid_with_query(self, app):
        """Test search form with query."""
        with app.test_request_context():
            formdata = MultiDict({
                "query": "test product",
                "category": "Test Category",
                "status": "1",
                "stock_filter": "in_stock"
            })
            form = SearchForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "All Categories"), ("Test Category", "Test Category")]
            assert form.validate() is True
    
    def test_invalid_long_query(self, app):
        """Test search form fails with query too long."""
        with app.test_request_context():
            formdata = MultiDict({
                "query": "x" * 101,  # Max is 100
                "category": "",
                "status": "",
                "stock_filter": ""
            })
            form = SearchForm(formdata=formdata)
            # Set category choices for validation
            form.category.choices = [("", "All Categories"), ("Test Category", "Test Category")]
            assert form.validate() is False
            assert len(form.query.errors) > 0