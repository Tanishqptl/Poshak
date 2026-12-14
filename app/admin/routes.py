# Admin routes for Poshak e-commerce application.
# Provides dashboard, product CRUD, category management, stock management, and order views.

from flask import Response, render_template, request, redirect, url_for, flash, session, abort
import logging
import mysql.connector
from app.admin import admin_bp
from app.admin.decorators import admin_required, login_required
from app.admin.forms import ProductForm, CategoryForm, StockAdjustmentForm, SearchForm
from app.products import Product, ProductRepository, OrderRepository
from app.auth.forms import LoginForm

logger = logging.getLogger(__name__)


@admin_bp.route("/login", methods=["GET", "POST"])
def admin_login() -> str | Response:
    """Handle admin login - accepts only admin accounts."""
    # Redirect if already logged in as admin
    if session.get("user_role") == "admin":
        return redirect(url_for("admin.dashboard"))

    form = LoginForm()

    try:
        validated = form.validate_on_submit()
    except mysql.connector.Error:
        logger.exception("Database error during admin login")
        flash("A database error occurred. Please try again later.", "danger")
        return render_template("admin/login.html", form=form)

    if validated:
        user = form.user
        # Reject non-admin users
        if user["role"] != "admin":
            form.password.errors.append("Access denied. Admin accounts only.")
            return render_template("admin/login.html", form=form)
        
        session["user_id"] = user["id"]
        session["user_email"] = user["email"]
        session["user_name"] = user["name"]
        session["user_role"] = user["role"]

        flash(f"Welcome back, {user['name']}!", "success")

        next_page = request.args.get("next")
        if next_page and next_page.startswith("/"):
            return redirect(next_page)

        return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html", form=form)


# =============================================================================
# REPOSITORY INSTANCES
# =============================================================================

product_repository = ProductRepository()
order_repository = OrderRepository()


# =============================================================================
# HELPER FUNCTIONS (using repository layer)
# =============================================================================

def get_categories() -> list[str]:
    """Retrieve all unique categories from the products table."""
    return product_repository.get_categories()


def get_product_by_id(product_id: int) -> dict | None:
    """Retrieve a single product by its ID."""
    return product_repository.get_by_id(product_id)


def update_product(product_id: int, name: str, category: str, description: str, price: float, stock: int, image_url: str | None) -> bool:
    """Update an existing product in the database."""
    return product_repository.update(product_id, name, category, description, price, stock, image_url)


def delete_product(product_id: int) -> bool:
    """Delete a product from the database."""
    return product_repository.delete(product_id)


def get_products_paginated(page: int = 1, per_page: int = 12, search_query: str | None = None, category: str | None = None, stock_filter: str | None = None) -> tuple[list[dict], int]:
    """Retrieve products with pagination, search, and filters."""
    return product_repository.get_paginated(page, per_page, search_query, category, stock_filter)


def get_product_stats() -> dict:
    """Get product statistics for dashboard."""
    return product_repository.get_stats()


# =============================================================================
# DASHBOARD ROUTES
# =============================================================================

@admin_bp.route("/")
@admin_required
def dashboard() -> str:
    """Admin dashboard with overview statistics."""
    try:
        stats = get_product_stats()
        recent_products = product_repository.get_recent(limit=5)
    except mysql.connector.Error:
        logger.exception("Database error loading admin dashboard")
        flash("A database error occurred while loading the dashboard.", "danger")
        stats = {
            "total_products": 0,
            "active_products": 0,
            "total_stock_value": 0,
            "low_stock_count": 0,
            "out_of_stock_count": 0,
            "total_categories": 0,
        }
        recent_products = []

    return render_template("admin/dashboard/index.html", stats=stats, recent_products=recent_products)


# =============================================================================
# PRODUCT ROUTES
# =============================================================================

@admin_bp.route("/products")
@admin_required
def products() -> str:
    """List all products with search, filter, and pagination."""
    # Get filter parameters from request
    page = request.args.get("page", 1, type=int)
    search_query = request.args.get("query", "", type=str)
    category = request.args.get("category", "", type=str)
    stock_filter = request.args.get("stock_filter", "", type=str)
    
    # Get products with pagination and filters
    try:
        products, total = get_products_paginated(
            page=page,
            per_page=12,
            search_query=search_query,
            category=category,
            stock_filter=stock_filter
        )
        categories = get_categories()
    except mysql.connector.Error:
        logger.exception("Database error loading product list")
        flash("A database error occurred while loading products.", "danger")
        products, total, categories = [], 0, []
    
    # Create search form with current values
    form = SearchForm()
    form.category.choices = [("", "All Categories")] + [(c, c) for c in categories]
    form.query.data = search_query
    form.category.data = category
    form.stock_filter.data = stock_filter
    
    # Pagination info
    per_page = 12
    total_pages = (total + per_page - 1) // per_page
    
    return render_template(
        "admin/products/list.html",
        products=products,
        categories=categories,
        form=form,
        page=page,
        total_pages=total_pages,
        total=total,
        search_query=search_query,
        selected_category=category,
        selected_stock_filter=stock_filter
    )


@admin_bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def new_product() -> str | Response:
    """Create a new product."""
    form = ProductForm()
    try:
        form.category.choices = [("", "Select Category")] + [(c, c) for c in get_categories()]
    except mysql.connector.Error:
        logger.exception("Database error loading categories for product form")
        flash("A database error occurred. Please try again later.", "danger")
        form.category.choices = [("", "Select Category")]

    if form.validate_on_submit():
        # Create product object
        product = Product(
            name=form.name.data,
            category=form.category.data,
            description=form.description.data or "",
            price=form.price.data,
            stock=form.stock.data,
            image_url=form.image_url.data or None
        )

        # Save to database
        try:
            product_repository.add_product(product)
            flash(f"Product '{product.name}' created successfully!", "success")
            return redirect(url_for("admin.products"))
        except mysql.connector.Error:
            logger.exception("Database error creating product")
            flash("A database error occurred while saving the product. Please try again later.", "danger")
        except Exception:
            logger.exception("Unexpected error creating product")
            flash("An unexpected error occurred while saving the product. Please try again later.", "danger")

    return render_template("admin/products/form.html", form=form, title="Add New Product")


@admin_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id: int) -> str | Response:
    """Edit an existing product."""
    try:
        product = get_product_by_id(product_id)
    except mysql.connector.Error:
        logger.exception("Database error loading product %s for edit", product_id)
        flash("A database error occurred. Please try again later.", "danger")
        return redirect(url_for("admin.products"))
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("admin.products"))

    form = ProductForm()
    try:
        form.category.choices = [("", "Select Category")] + [(c, c) for c in get_categories()]
    except mysql.connector.Error:
        logger.exception("Database error loading categories for product form")
        flash("A database error occurred. Please try again later.", "danger")
        form.category.choices = [("", "Select Category")]

    if form.validate_on_submit():
        # Update product in database
        try:
            success = update_product(
                product_id=product_id,
                name=form.name.data,
                category=form.category.data,
                description=form.description.data or "",
                price=form.price.data,
                stock=form.stock.data,
                image_url=form.image_url.data or None
            )
        except mysql.connector.Error:
            logger.exception("Database error updating product %s", product_id)
            flash("A database error occurred while saving the product. Please try again later.", "danger")
            return render_template("admin/products/form.html", form=form, title="Edit Product", product=product)
        
        if success:
            flash(f"Product '{form.name.data}' updated successfully!", "success")
            return redirect(url_for("admin.products"))
        else:
            flash("Failed to update product. Product may not exist.", "danger")
    
    elif request.method == "GET":
        # Pre-populate form with existing product data
        form.id.data = product["id"]
        form.name.data = product["name"]
        form.category.data = product["category"]
        form.description.data = product["description"]
        form.price.data = product["price"]
        form.stock.data = product["stock"]
        form.image_url.data = product["image_url"] or ""
        # is_active field defaults to active (1) since column doesn't exist yet
        form.is_active.data = 1
    
    return render_template("admin/products/form.html", form=form, title="Edit Product", product=product)


@admin_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product_route(product_id: int) -> Response:
    """Delete a product (POST only for safety)."""
    try:
        product = get_product_by_id(product_id)
    except mysql.connector.Error:
        logger.exception("Database error loading product %s for deletion", product_id)
        flash("A database error occurred. Please try again later.", "danger")
        return redirect(url_for("admin.products"))
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("admin.products"))

    product_name = product["name"]

    try:
        success = delete_product(product_id)
    except mysql.connector.Error:
        logger.exception("Database error deleting product %s", product_id)
        flash("A database error occurred while deleting the product. Please try again later.", "danger")
        return redirect(url_for("admin.products"))
    if success:
        flash(f"Product '{product_name}' deleted successfully!", "success")
    else:
        flash("Failed to delete product.", "danger")
    
    return redirect(url_for("admin.products"))


# =============================================================================
# CATEGORY ROUTES
# =============================================================================

@admin_bp.route("/categories")
@admin_required
def categories() -> str:
    """List all categories with product counts."""
    try:
        categories = product_repository.list_categories_with_counts()
    except mysql.connector.Error:
        logger.exception("Database error loading categories")
        flash("A database error occurred while loading categories.", "danger")
        categories = []

    return render_template("admin/categories/list.html", categories=categories)


@admin_bp.route("/categories/new", methods=["GET", "POST"])
@admin_required
def new_category() -> Response:
    """Create a new category (redirects to product creation with new category)."""
    flash("Categories are created automatically when adding products. Please add a product with the new category name.", "info")
    return redirect(url_for("admin.new_product"))


# =============================================================================
# STOCK ROUTES
# =============================================================================

@admin_bp.route("/stock")
@admin_required
def stock() -> str:
    """View stock levels for all products."""
    try:
        products = product_repository.get_stock_levels()
    except mysql.connector.Error:
        logger.exception("Database error loading stock levels")
        flash("A database error occurred while loading stock levels.", "danger")
        products = []
    
    # Calculate totals
    total_products = len(products)
    total_stock = sum(p["stock"] for p in products)
    total_value = sum(p["stock_value"] for p in products)
    low_stock = [p for p in products if 0 < p["stock"] < 5]
    out_of_stock = [p for p in products if p["stock"] == 0]
    
    return render_template(
        "admin/stock/index.html",
        products=products,
        total_products=total_products,
        total_stock=total_stock,
        total_value=total_value,
        low_stock_count=len(low_stock),
        out_of_stock_count=len(out_of_stock)
    )


@admin_bp.route("/stock/<int:product_id>/adjust", methods=["GET", "POST"])
@admin_required
def adjust_stock(product_id: int) -> str | Response:
    """Adjust stock level for a specific product."""
    try:
        product = get_product_by_id(product_id)
    except mysql.connector.Error:
        logger.exception("Database error loading product %s for stock adjustment", product_id)
        flash("A database error occurred. Please try again later.", "danger")
        return redirect(url_for("admin.stock"))
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("admin.stock"))
    
    form = StockAdjustmentForm()
    
    if form.validate_on_submit():
        adjustment = form.adjustment.data
        new_stock = product["stock"] + adjustment
        
        if new_stock < 0:
            flash(f"Cannot reduce stock below 0. Current stock: {product['stock']}", "danger")
            return render_template("admin/stock/adjust.html", form=form, product=product)
        
        # Update stock
        try:
            success = update_product(
                product_id=product_id,
                name=product["name"],
                category=product["category"],
                description=product["description"],
                price=product["price"],
                stock=new_stock,
                image_url=product["image_url"]
            )
        except mysql.connector.Error:
            logger.exception("Database error adjusting stock for product %s", product_id)
            flash("A database error occurred while adjusting stock. Please try again later.", "danger")
            return render_template("admin/stock/adjust.html", form=form, product=product)
        
        if success:
            action = "increased" if adjustment > 0 else "decreased"
            flash(f"Stock {action} by {abs(adjustment)}. New stock level: {new_stock}. Reason: {form.reason.data}", "success")
            return redirect(url_for("admin.stock"))
        else:
            flash("Failed to adjust stock.", "danger")
    
    elif request.method == "GET":
        form.product_id.data = product["id"]
        form.product_name.data = product["name"]
        form.current_stock.data = product["stock"]
    
    return render_template("admin/stock/adjust.html", form=form, product=product)


# =============================================================================
# ORDER ROUTES
# =============================================================================

@admin_bp.route("/orders")
@admin_required
def orders() -> str:
    """List all orders with filtering and pagination."""
    # Get filter parameters from request
    page = request.args.get("page", 1, type=int)
    status_filter = request.args.get("status", "", type=str)
    search_query = request.args.get("query", "", type=str)
    
    per_page = 20
    
    try:
        all_orders = order_repository.get_all_orders()
    except mysql.connector.Error:
        logger.exception("Database error loading orders")
        flash("A database error occurred while loading orders.", "danger")
        all_orders = []
    
    # Apply filters in Python (since dataset is small for admin)
    filtered_orders = all_orders
    if status_filter:
        filtered_orders = [o for o in filtered_orders if o["status"] == status_filter]
    if search_query:
        search_lower = search_query.lower()
        filtered_orders = [
            o for o in filtered_orders
            if search_lower in str(o["id"]).lower()
            or search_lower in (o.get("order_reference") or "").lower()
            or search_lower in (o.get("customer_name") or "").lower()
            or search_lower in (o.get("customer_email") or "").lower()
        ]
    
    # Pagination
    total = len(filtered_orders)
    total_pages = (total + per_page - 1) // per_page
    start = (page - 1) * per_page
    end = start + per_page
    orders_page = filtered_orders[start:end]
    
    # Get unique statuses for filter dropdown
    statuses = sorted(set(o["status"] for o in all_orders if o["status"]))
    
    return render_template(
        "admin/orders/list.html",
        orders=orders_page,
        page=page,
        total_pages=total_pages,
        total=total,
        status_filter=status_filter,
        search_query=search_query,
        statuses=statuses
    )


@admin_bp.route("/orders/<int:order_id>")
@admin_required
def order_detail(order_id: int) -> str | Response:
    """View order details with items and status update."""
    try:
        order = order_repository.get_order_by_id(order_id)
    except mysql.connector.Error:
        logger.exception("Database error loading order %s", order_id)
        flash("A database error occurred while loading the order.", "danger")
        return redirect(url_for("admin.orders"))
    
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for("admin.orders"))
    
    try:
        items = order_repository.get_order_items(order_id)
    except mysql.connector.Error:
        logger.exception("Database error loading items for order %s", order_id)
        flash("A database error occurred while loading order items.", "danger")
        items = []
    
    # Status options for the update form
    status_options = ["pending", "processing", "shipped", "delivered", "cancelled"]
    
    return render_template(
        "admin/orders/detail.html",
        order=order,
        items=items,
        status_options=status_options
    )


@admin_bp.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id: int) -> Response:
    """Update order status."""
    new_status = request.form.get("status", "").strip()
    
    if not new_status:
        flash("Status is required.", "danger")
        return redirect(url_for("admin.order_detail", order_id=order_id))
    
    valid_statuses = ["pending", "processing", "shipped", "delivered", "cancelled"]
    if new_status not in valid_statuses:
        flash("Invalid status.", "danger")
        return redirect(url_for("admin.order_detail", order_id=order_id))
    
    try:
        order = order_repository.get_order_by_id(order_id)
    except mysql.connector.Error:
        logger.exception("Database error loading order %s for status update", order_id)
        flash("A database error occurred. Please try again later.", "danger")
        return redirect(url_for("admin.orders"))
    
    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for("admin.orders"))
    
    try:
        success = order_repository.update_order_status(order_id, new_status)
    except mysql.connector.Error:
        logger.exception("Database error updating order %s status", order_id)
        flash("A database error occurred while updating the order status.", "danger")
        return redirect(url_for("admin.order_detail", order_id=order_id))
    
    if success:
        flash(f"Order {order.get('order_reference', order_id)} status updated to '{new_status}'.", "success")
    else:
        flash("Failed to update order status. Order may not exist.", "danger")
    
    return redirect(url_for("admin.order_detail", order_id=order_id))