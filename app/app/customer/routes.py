# Customer routes for Poshak e-commerce application.
# Provides customer-facing functionality: homepage, product catalogue, and shopping cart.
#
# NOTE: The homepage (/) and product catalogue (/products) routes remain in
# app/__init__.py to preserve existing endpoint names ('home' and 'products').
# Cart-related routes are defined here under the /customer/ URL prefix.

from decimal import Decimal
import json
import logging
import mysql.connector
from flask import render_template, request, redirect, url_for, flash, session, jsonify
from app.admin.decorators import login_required
from app.customer import customer_bp
from app.db import get_db_connection
from app.products import ProductRepository
from app.services.gemini import get_support_response, is_available
from app.services.qr_code import generate_order_reference, get_cached_qr, start_order_qr_generation

repository = ProductRepository()
logger = logging.getLogger(__name__)


def _get_cart() -> dict:
    """Retrieve the cart from the session.

    Returns:
        A dict mapping product ID (str) to quantity (int).
    """
    return session.get("cart", {})


def _save_cart(cart: dict) -> None:
    """Persist the cart to the session.

    Args:
        cart: A dict mapping product ID (str) to quantity (int).
    """
    session["cart"] = cart
    session.modified = True


def _cart_item_count(cart: dict) -> int:
    """Calculate the total number of items in the cart.

    Args:
        cart: A dict mapping product ID (str) to quantity (int).

    Returns:
        Total quantity of all items.
    """
    return sum(cart.values())


@customer_bp.route("/customer/cart")
def cart() -> str:
    """Display the shopping cart contents.

    Retrieves current product details and prices from the database for each
    item in the session cart. Items whose products have been deleted are
    silently removed from the cart.
    """
    cart = _get_cart()
    cart_items = []
    total = Decimal("0.00")
    deleted_product_ids = []

    # Iterate over a copy to avoid "dictionary changed size during iteration"
    for product_id_str, quantity in list(cart.items()):
        try:
            product_id = int(product_id_str)
        except (ValueError, TypeError):
            deleted_product_ids.append(product_id_str)
            continue

        product = repository.get_by_id(product_id)
        if product is None:
            # Product no longer exists — mark for removal
            deleted_product_ids.append(product_id_str)
            continue

        unit_price = Decimal(str(product["price"]))
        subtotal = unit_price * quantity
        total += subtotal

        cart_items.append(
            {
                "product_id": product_id,
                "name": product["name"],
                "category": product.get("category", ""),
                "image_url": product.get("image_url"),
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": subtotal,
                "stock": product.get("stock", 0),
            }
        )

    # Remove deleted products from cart after iteration
    for product_id_str in deleted_product_ids:
        cart.pop(product_id_str, None)

    _save_cart(cart)

    return render_template(
        "customer/cart.html",
        cart_items=cart_items,
        total=total,
        item_count=_cart_item_count(cart),
    )


@customer_bp.route("/customer/cart/add/<int:product_id>", methods=["POST"])
def add_to_cart(product_id: int):
    """Add a product to the shopping cart.

    Validates that the product exists, is in stock, and the requested
    quantity is a positive integer. If the product is already in the cart,
    its quantity is increased.
    """
    cart = _get_cart()

    # Validate quantity
    try:
        quantity = int(request.form.get("quantity", "1"))
    except (ValueError, TypeError):
        flash("Invalid quantity.", "danger")
        return redirect(url_for("customer.cart"))

    if quantity < 1:
        flash("Quantity must be at least 1.", "danger")
        return redirect(url_for("customer.cart"))

    # Fetch product from database to verify existence, price, and stock
    product = repository.get_by_id(product_id)
    if product is None:
        flash("Product not found.", "danger")
        return redirect(url_for("customer.cart"))

    if product.get("stock", 0) < 1:
        flash("This product is out of stock.", "warning")
        return redirect(url_for("products"))

    current_cart_qty = cart.get(str(product_id), 0)
    new_quantity = current_cart_qty + quantity

    if new_quantity > product.get("stock", 0):
        flash(
            f"Only {product.get('stock', 0)} unit(s) of '{product['name']}' "
            f"are available. You already have {current_cart_qty} in your cart.",
            "warning",
        )
        return redirect(url_for("products"))

    cart[str(product_id)] = new_quantity
    _save_cart(cart)

    flash(
        f"Added {quantity} x '{product['name']}' to your cart.",
        "success",
    )
    return redirect(url_for("customer.cart"))


@customer_bp.route("/customer/cart/update/<int:product_id>", methods=["POST"])
def update_cart_item(product_id: int):
    """Update the quantity of a product in the cart.

    Validates that the product exists, is in stock, and the new quantity
    is a positive integer not exceeding available stock.
    """
    cart = _get_cart()

    if str(product_id) not in cart:
        flash("Product not found in your cart.", "warning")
        return redirect(url_for("customer.cart"))

    # Validate quantity
    try:
        quantity = int(request.form.get("quantity", "1"))
    except (ValueError, TypeError):
        flash("Invalid quantity.", "danger")
        return redirect(url_for("customer.cart"))

    if quantity < 1:
        flash("Quantity must be at least 1.", "danger")
        return redirect(url_for("customer.cart"))

    # Fetch product from database to verify stock
    product = repository.get_by_id(product_id)
    if product is None:
        # Product was deleted — remove from cart
        cart.pop(str(product_id), None)
        _save_cart(cart)
        flash("Product has been removed and is no longer available.", "warning")
        return redirect(url_for("customer.cart"))

    if quantity > product.get("stock", 0):
        flash(
            f"Only {product.get('stock', 0)} unit(s) of '{product['name']}' "
            f"are available.",
            "warning",
        )
        return redirect(url_for("customer.cart"))

    cart[str(product_id)] = quantity
    _save_cart(cart)

    flash(
        f"Updated '{product['name']}' quantity to {quantity}.",
        "success",
    )
    return redirect(url_for("customer.cart"))


@customer_bp.route("/customer/cart/remove/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id: int):
    """Remove a product from the shopping cart."""
    cart = _get_cart()

    if str(product_id) in cart:
        product_name = None
        product = repository.get_by_id(product_id)
        if product is not None:
            product_name = product["name"]

        cart.pop(str(product_id), None)
        _save_cart(cart)

        if product_name:
            flash(f"Removed '{product_name}' from your cart.", "info")
        else:
            flash("Item removed from your cart.", "info")
    else:
        flash("Product not found in your cart.", "warning")

    return redirect(url_for("customer.cart"))


@customer_bp.route("/customer/products/<int:product_id>")
def product_detail(product_id: int):
    """Display product detail page.

    Retrieves the product from the database and renders its details.
    Redirects to the product catalogue with a warning if the product
    does not exist or has been deleted.
    """
    product = repository.get_by_id(product_id)
    if product is None:
        flash("Product not found.", "warning")
        return redirect(url_for("products"))

    return render_template(
        "customer/product_detail.html",
        product=product,
    )


@customer_bp.route("/customer/support", methods=["POST"])
def customer_support() -> str:
    """Handle customer support messages via the Gemini Developer API.

    Expects JSON payload with 'message' field.
    Returns JSON with 'response' field containing the assistant's reply.
    Never exposes API keys to the browser.
    """
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()

    if not message:
        return jsonify({"error": "Message is required."}), 400

    if len(message) > 1000:
        return jsonify({"error": "Message is too long (max 1000 characters)."}), 400

    try:
        response = get_support_response(message)
    except Exception as exc:
        # Log error but return safe response to client
        logger = __import__("logging").getLogger(__name__)
        logger.error("Support chat error: %s", exc)
        return jsonify({"error": "Support service temporarily unavailable."}), 503

    return jsonify({"response": response})


@customer_bp.route("/customer/checkout", methods=["GET", "POST"])
def checkout() -> str:
    """Display checkout page and handle order placement.

    GET: Show checkout form with cart summary and delivery details.
    POST: Validate cart, save order to database, clear cart, show confirmation.

    Payment method: Cash on Delivery (COD) only.
    No online payment gateways, PayPal, or card processing.
    """
    cart = _get_cart()

    # Validate cart: must have items and all products must exist with sufficient stock
    if not cart:
        flash("Your cart is empty. Add items before checking out.", "warning")
        return redirect(url_for("customer.cart"))

    # Build order summary and validate each product
    cart_items = []
    total = Decimal("0.00")
    for product_id_str, quantity in list(cart.items()):
        try:
            product_id = int(product_id_str)
        except (ValueError, TypeError):
            flash("Invalid product in cart.", "danger")
            return redirect(url_for("customer.cart"))

        product = repository.get_by_id(product_id)
        if product is None:
            flash(f"Product ID {product_id} no longer available. Cart cleared.", "warning")
            cart.clear()
            _save_cart(cart)
            return redirect(url_for("customer.cart"))

        if product.get("stock", 0) < 1:
            flash(f"Product '{product['name']}' is out of stock. Cart cleared.", "warning")
            cart.clear()
            _save_cart(cart)
            return redirect(url_for("customer.cart"))

        if quantity > product.get("stock", 0):
            flash(
                f"Only {product.get('stock', 0)} unit(s) of '{product['name']}' "
                f"are available.",
                "warning",
            )
            return redirect(url_for("customer.cart"))

        unit_price = Decimal(str(product["price"]))
        subtotal = unit_price * quantity
        total += subtotal

        cart_items.append(
            {
                "product_id": product_id,
                "name": product["name"],
                "category": product.get("category", ""),
                "description": product.get("description", "") or "",
                "image_url": product.get("image_url"),
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": subtotal,
                "stock": product.get("stock", 0),
            }
        )

    # Save cart after processing so removed products and adjusted quantities persist
    _save_cart(cart)

    if request.method == "GET":
        # Display checkout form
        return render_template(
            "customer/checkout.html",
            cart_items=cart_items,
            total=total,
            customer_name=session.get("user_name", ""),
            customer_email=session.get("user_email", ""),
        )

    # --- POST: Process order ---
    # orders.user_id is NOT NULL (FK to users), so checkout requires an
    # account. Guests may view the form but must log in to place an order.
    user_id = session.get("user_id")
    if not user_id:
        flash("Please log in to place an order.", "warning")
        return redirect(
            url_for("auth.login", next=url_for("customer.checkout"))
        )

    # Collect form data
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    # Basic validation
    if not name or not email or not address:
        flash("All fields are required.", "danger")
        return redirect(url_for("customer.checkout"))

    # Validate email format
    if "@" not in email or "." not in email:
        flash("Please enter a valid email address.", "danger")
        return redirect(url_for("customer.checkout"))

    # Use a database transaction to save the order and its items atomically.
    # Checkout intentionally does not modify product stock. Actual schema
    # (no customer_name/email/payment_method columns):
    # orders(user_id, order_reference, total_amount, status,
    # shipping_address); customer details come from the users join. The
    # public order_reference is random and unique; a (negligibly unlikely)
    # collision retries with a fresh reference inside the same transaction.
    conn = None
    cursor = None
    order_reference = None
    order_id = None
    try:
        conn = get_db_connection()
        conn.autocommit = False  # explicit transaction (default conn is autocommit)
        cursor = conn.cursor()

        cursor.execute("SAVEPOINT checkout_order")
        for _attempt in range(5):
            order_reference = generate_order_reference()
            try:
                cursor.execute(
                    "INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (user_id, order_reference, total, "pending", address),
                )
                order_id = cursor.lastrowid
                break
            except mysql.connector.IntegrityError:
                cursor.execute("ROLLBACK TO SAVEPOINT checkout_order")
        if order_id is None:
            raise mysql.connector.IntegrityError("Could not allocate a unique order reference")

        # Insert order items (snapshots of product data at purchase time,
        # including the description used later in the QR order summary)
        for item in cart_items:
            cursor.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, product_description, product_price, quantity) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    order_id,
                    item["product_id"],
                    item["name"],
                    item.get("description") or None,
                    item["unit_price"],
                    item["quantity"],
                ),
            )

        conn.commit()
    except Exception:
        logger.exception("Checkout database error while saving order")
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        flash("A database error occurred while saving your order. Please try again later.", "danger")
        return redirect(url_for("customer.checkout"))
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    # Clear cart only after successful commit
    cart.clear()
    _save_cart(cart)

    # Order confirmation. The QR code is loaded lazily by the confirmation
    # page via the order_qr endpoint, so the external OpenQR request never
    # blocks checkout/order creation. Failure simply omits the QR image.
    flash(f"Order {order_reference} placed successfully! Please pay cash on delivery.", "success")
    return render_template(
        "customer/order_confirmation.html",
        order_id=order_id,
        order_reference=order_reference,
        total=total,
        cart_items=cart_items,
        qr_code=None,
        shipping_address=address,
    )


@customer_bp.route("/customer/orders")
@login_required
def orders() -> str:
    """Display the logged-in customer's order history.

    Columns: 0=id, 1=status, 2=total_amount, 3=created_at,
    4=customer_name, 5=customer_email, 6=order_reference.
    """
    user_id = session.get("user_id")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT o.id, o.status, o.total_amount, o.created_at, "
            "cu.name AS customer_name, cu.email AS customer_email, "
            "o.order_reference "
            "FROM orders o "
            "LEFT JOIN users cu ON o.user_id = cu.id "
            "WHERE o.user_id = %s "
            "ORDER BY o.created_at DESC, o.id DESC",
            (user_id,),
        )
        order_rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return render_template("customer/orders.html", orders=order_rows)


@customer_bp.route("/customer/orders/<int:order_id>")
@login_required
def order_detail(order_id: int) -> str:
    """Display one of the logged-in customer's orders.

    Columns: 0=id, 1=status, 2=total_amount, 3=created_at,
    4=customer_name, 5=customer_email, 6=shipping_address,
    7=order_reference.
    """
    user_id = session.get("user_id")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT o.id, o.status, o.total_amount, o.created_at, "
            "cu.name AS customer_name, cu.email AS customer_email, "
            "o.shipping_address, o.order_reference "
            "FROM orders o "
            "LEFT JOIN users cu ON o.user_id = cu.id "
            "WHERE o.id = %s AND o.user_id = %s",
            (order_id, user_id),
        )
        order = cursor.fetchone()

        items = []
        if order is not None:
            cursor.execute(
                "SELECT product_name, product_price, quantity, product_description "
                "FROM order_items WHERE order_id = %s",
                (order_id,),
            )
            items = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    if order is None:
        flash("Order not found.", "warning")
        return redirect(url_for("customer.orders"))

    return render_template(
        "customer/order_detail.html", order=order, items=items
    )


@customer_bp.route("/customer/orders/<int:order_id>/qr")
@login_required
def order_qr(order_id: int):
    """Return the QR data URL for one of the logged-in customer's orders.

    Called lazily by the order confirmation page so checkout never blocks
    on the external OpenQR service. If the QR is not cached yet, background
    generation is started and {"qr_code": null, "ready": false} is returned
    immediately; the page polls until the cache is populated. Returns 404
    JSON for orders owned by someone else.
    """
    user_id = session.get("user_id")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM orders WHERE id = %s AND user_id = %s",
            (order_id, user_id),
        )
        owned = cursor.fetchone() is not None
    finally:
        cursor.close()
        conn.close()

    if not owned:
        return jsonify({"error": "Order not found."}), 404

    cached_qr = get_cached_qr(order_id)
    if cached_qr:
        return jsonify({"qr_code": cached_qr, "ready": True})

    start_order_qr_generation(order_id)
    return jsonify({"qr_code": None, "ready": False})
