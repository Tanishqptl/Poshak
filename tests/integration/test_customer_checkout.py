"""Integration tests for COD checkout, QR confirmation, and order history."""

import re
import uuid

import pytest

from app.services.qr_code import generate_order_reference


def _make_user(db_connection, prefix="cust"):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"
    cursor = db_connection.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
            (email, "hash", "Checkout Customer", "customer"),
        )
        db_connection.commit()
        return cursor.lastrowid, email
    finally:
        cursor.close()


def _make_product(db_connection, price=10.00, stock=5, description="desc"):
    cursor = db_connection.cursor()
    try:
        cursor.execute(
            "INSERT INTO products (name, category, description, price, stock, image_url) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            ("Checkout Product", "Test", description, price, stock, None),
        )
        db_connection.commit()
        return cursor.lastrowid
    finally:
        cursor.close()


def _cleanup(db_connection, user_id=None, product_id=None, order_id=None):
    cursor = db_connection.cursor()
    try:
        if order_id:
            cursor.execute("DELETE FROM order_items WHERE order_id = %s", (order_id,))
            cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        if product_id:
            cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
        if user_id:
            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db_connection.commit()
    finally:
        cursor.close()


def _login(client, user_id, email):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["user_name"] = "Checkout Customer"
        sess["user_email"] = email
        sess["user_role"] = "customer"


class TestCheckoutFlow:
    def test_guest_post_redirects_to_login_and_creates_no_order(
        self, client, db_connection
    ):
        product_id = _make_product(db_connection)
        try:
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 1}

            response = client.post(
                "/customer/checkout",
                data={
                    "name": "Guest",
                    "email": "guest@test.com",
                    "address": "1 Guest Street",
                },
                follow_redirects=False,
            )
            assert response.status_code == 302
            assert "/auth/login" in response.location

            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT COUNT(*) FROM orders WHERE shipping_address = %s",
                    ("1 Guest Street",),
                )
                assert cursor.fetchone()[0] == 0
            finally:
                cursor.close()
        finally:
            _cleanup(db_connection, product_id=product_id)

    def test_successful_cod_order_with_qr_does_not_modify_stock(
        self, monkeypatch, client, db_connection
    ):
        import time

        import app.services.qr_code as qr_mod

        qr_calls = []

        def fake_qr(oid):
            qr_calls.append(oid)
            return "data:image/png;base64,FAKEQR"

        monkeypatch.setattr(qr_mod, "generate_order_qr", fake_qr)

        user_id, email = _make_user(db_connection)
        product_id = _make_product(db_connection, price=10.00, stock=5, description="Handwoven snapshot desc")
        order_id = None
        try:
            _login(client, user_id, email)
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 2}

            response = client.post(
                "/customer/checkout",
                data={
                    "name": "Checkout Customer",
                    "email": email,
                    "address": "42 COD Street",
                },
            )
            assert response.status_code == 200
            ref_match = re.search(rb"PSK-[0-9A-F]{16}", response.data)
            assert ref_match is not None
            confirmation_reference = ref_match.group(0).decode()
            assert b"Cash on Delivery" in response.data
            # QR is lazy: not generated during checkout POST (non-blocking),
            # and the confirmation page points at the QR endpoint instead.
            assert qr_calls == []
            assert b"FAKEQR" not in response.data
            assert b"order-qr-container" in response.data
            assert b"data-qr-url" in response.data
            assert b"/qr" in response.data
            assert "₹20.00".encode("utf-8") in response.data

            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT id, total_amount, status, shipping_address, order_reference "
                    "FROM orders WHERE user_id = %s",
                    (user_id,),
                )
                order = cursor.fetchone()
                assert order is not None
                order_id = order[0]
                assert float(order[1]) == 20.00
                assert order[2] == "pending"
                assert order[3] == "42 COD Street"
                assert order[4] == confirmation_reference
                assert re.fullmatch(r"PSK-[0-9A-F]{16}", order[4])

                cursor.execute(
                    "SELECT product_name, product_price, quantity, product_description FROM order_items "
                    "WHERE order_id = %s",
                    (order_id,),
                )
                items = cursor.fetchall()
                assert len(items) == 1
                assert items[0][0] == "Checkout Product"
                assert int(items[0][2]) == 2
                assert items[0][3] == "Handwoven snapshot desc"

                cursor.execute("SELECT stock FROM products WHERE id = %s", (product_id,))
                assert cursor.fetchone()[0] == 5  # checkout must not modify stock
            finally:
                cursor.close()

            # Lazy QR endpoint: background generation starts on first poll,
            # then the cached QR is returned for the order's owner.
            qr_payload = None
            for _ in range(50):
                qr_response = client.get(f"/customer/orders/{order_id}/qr")
                assert qr_response.status_code == 200
                qr_payload = qr_response.get_json()
                if qr_payload.get("qr_code"):
                    break
                time.sleep(0.05)
            assert qr_payload["qr_code"] == "data:image/png;base64,FAKEQR"
            assert qr_calls == [order_id]
            qr_mod._qr_cache.pop(order_id, None)
        finally:
            _cleanup(db_connection, user_id, product_id, order_id)

    def test_confirmation_works_when_qr_unavailable(
        self, monkeypatch, client, db_connection
    ):
        import app.services.qr_code as qr_mod

        monkeypatch.setattr(qr_mod, "generate_order_qr", lambda oid: None)

        user_id, email = _make_user(db_connection)
        product_id = _make_product(db_connection)
        order_id = None
        try:
            _login(client, user_id, email)
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 1}

            response = client.post(
                "/customer/checkout",
                data={"name": "Checkout Customer", "email": email, "address": "7 QR Street"},
            )
            assert response.status_code == 200
            assert re.search(rb"PSK-[0-9A-F]{16}", response.data) is not None

            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT id FROM orders WHERE user_id = %s", (user_id,)
                )
                row = cursor.fetchone()
                assert row is not None
                order_id = row[0]
            finally:
                cursor.close()

            # Lazy QR endpoint reports unavailable gracefully (null, not an error page).
            qr_response = client.get(f"/customer/orders/{order_id}/qr")
            assert qr_response.status_code == 200
            assert qr_response.get_json()["qr_code"] is None
        finally:
            _cleanup(db_connection, user_id, product_id, order_id)

    def test_checkout_rejects_quantity_above_stock(
        self, client, db_connection
    ):
        user_id, email = _make_user(db_connection)
        product_id = _make_product(db_connection, stock=1)
        order_id = None
        try:
            _login(client, user_id, email)
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 3}

            response = client.post(
                "/customer/checkout",
                data={"name": "Checkout Customer", "email": email, "address": "9 Stock Street"},
                follow_redirects=True,
            )
            assert response.status_code == 200
            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT id FROM orders WHERE user_id = %s", (user_id,)
                )
                row = cursor.fetchone()
                assert row is None
                order_id = row[0] if row else None
            finally:
                cursor.close()
        finally:
            _cleanup(db_connection, user_id, product_id, order_id)

    def test_checkout_rolls_back_when_order_item_insert_fails(
        self, monkeypatch, client, db_connection
    ):
        """A failure inserting order_items must roll back the order/Cart preserved."""
        import app.customer.routes as customer_routes

        user_id, email = _make_user(db_connection)
        product_id = _make_product(db_connection, price=10.00, stock=5)
        order_id = None
        try:
            def oversized_product(pid):
                return {
                    "id": product_id,
                    "name": "X" * 300,  # exceeds order_items.product_name VARCHAR(255)
                    "category": "Test",
                    "price": "10.00",
                    "stock": 5,
                    "image_url": None,
                }

            monkeypatch.setattr(
                customer_routes.repository, "get_by_id", oversized_product
            )
            _login(client, user_id, email)
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 1}

            response = client.post(
                "/customer/checkout",
                data={"name": "Checkout Customer", "email": email, "address": "9 Rollback Street"},
                follow_redirects=True,
            )
            assert response.status_code == 200
            assert b"database error" in response.data.lower()

            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT id FROM orders WHERE user_id = %s", (user_id,)
                )
                assert cursor.fetchone() is None  # order insert was rolled back
                cursor.execute("SELECT stock FROM products WHERE id = %s", (product_id,))
                assert cursor.fetchone()[0] == 5  # stock unchanged
            finally:
                cursor.close()

            with client.session_transaction() as sess:
                assert sess.get("cart") == {str(product_id): 1}  # cart preserved
        finally:
            _cleanup(db_connection, user_id, product_id, order_id)


class TestCustomerOrderHistory:
    def _seed_order(self, db_connection, user_id, total=99.50):
        reference = generate_order_reference()
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address) "
                "VALUES (%s, %s, %s, %s, %s)",
                (user_id, reference, total, "pending", "123 History Street"),
            )
            db_connection.commit()
            order_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, product_description, product_price, quantity) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (order_id, None, "History Product", "Seeded description", total, 1),
            )
            db_connection.commit()
            return order_id, reference
        finally:
            cursor.close()

    def test_history_requires_login(self, client):
        response = client.get("/customer/orders", follow_redirects=False)
        assert response.status_code == 302
        assert "/auth/login" in response.location

    def test_history_lists_only_own_orders(self, client, db_connection):
        user_id, email = _make_user(db_connection)
        other_id, _ = _make_user(db_connection, prefix="other")
        order_id, reference = self._seed_order(db_connection, user_id)
        other_order_id, _other_ref = self._seed_order(db_connection, other_id, total=11.00)
        try:
            _login(client, user_id, email)
            response = client.get("/customer/orders")
            assert response.status_code == 200
            assert reference.encode() in response.data
            assert b"99.50" in response.data
            assert b"11.00" not in response.data
        finally:
            _cleanup(db_connection, user_id, order_id=order_id)
            _cleanup(db_connection, other_id, order_id=other_order_id)

    def test_detail_shows_items_and_address(self, client, db_connection):
        user_id, email = _make_user(db_connection)
        order_id, reference = self._seed_order(db_connection, user_id)
        try:
            _login(client, user_id, email)
            response = client.get(f"/customer/orders/{order_id}")
            assert response.status_code == 200
            assert reference.encode() in response.data
            assert b"History Product" in response.data
            assert b"Seeded description" in response.data
            assert b"123 History Street" in response.data
            assert b"Checkout Customer" in response.data
            assert email.encode() in response.data
        finally:
            _cleanup(db_connection, user_id, order_id=order_id)

    def test_detail_of_other_customers_order_is_not_found(
        self, client, db_connection
    ):
        owner_id, _ = _make_user(db_connection, prefix="owner")
        other_id, other_email = _make_user(db_connection, prefix="intruder")
        order_id, _reference = self._seed_order(db_connection, owner_id)
        try:
            _login(client, other_id, other_email)
            response = client.get(f"/customer/orders/{order_id}", follow_redirects=True)
            assert response.status_code == 200
            assert b"Order not found" in response.data
            assert b"History Product" not in response.data
        finally:
            _cleanup(db_connection, owner_id, order_id=order_id)
            _cleanup(db_connection, other_id)


class TestCartCheckoutButton:
    def test_proceed_to_checkout_button_shown_with_items(
        self, client, db_connection
    ):
        product_id = _make_product(db_connection)
        try:
            with client.session_transaction() as sess:
                sess["cart"] = {str(product_id): 1}

            response = client.get("/customer/cart")
            assert response.status_code == 200
            assert b"Proceed to Checkout" in response.data
            assert b'href="/customer/checkout"' in response.data
        finally:
            _cleanup(db_connection, product_id=product_id)

    def test_proceed_to_checkout_button_hidden_when_cart_empty(self, client):
        with client.session_transaction() as sess:
            sess["cart"] = {}

        response = client.get("/customer/cart")
        assert response.status_code == 200
        assert b"Your cart is empty" in response.data
        assert b"Proceed to Checkout" not in response.data


class TestMyOrdersNavAndQrEndpoint:
    def test_my_orders_link_shown_when_logged_in(self, client):
        with client.session_transaction() as sess:
            sess["user_id"] = 999
            sess["user_name"] = "Nav Customer"
            sess["user_role"] = "customer"

        response = client.get("/customer/cart")
        assert response.status_code == 200
        assert b"My Orders" in response.data
        assert b'href="/customer/orders"' in response.data

    def test_my_orders_link_hidden_for_guests(self, client):
        response = client.get("/customer/cart")
        assert response.status_code == 200
        assert b'href="/customer/orders"' not in response.data

    def test_qr_endpoint_requires_login(self, client):
        response = client.get("/customer/orders/1/qr", follow_redirects=False)
        assert response.status_code == 302
        assert "/auth/login" in response.location

    def test_qr_endpoint_rejects_other_customers_order(
        self, client, db_connection
    ):
        owner_id, _ = _make_user(db_connection, prefix="qrowner")
        other_id, other_email = _make_user(db_connection, prefix="qrother")
        cursor = db_connection.cursor()
        order_id = None
        try:
            cursor.execute(
                "INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address) "
                "VALUES (%s, %s, %s, %s, %s)",
                (owner_id, generate_order_reference(), "10.00", "pending", "1 QR Street"),
            )
            db_connection.commit()
            order_id = cursor.lastrowid
        finally:
            cursor.close()

        calls = []
        import app.services.qr_code as qr_mod

        original = qr_mod.generate_order_qr
        qr_mod.generate_order_qr = lambda oid: calls.append(oid) or "data:x"
        try:
            _login(client, other_id, other_email)
            response = client.get(f"/customer/orders/{order_id}/qr")
            assert response.status_code == 404
            assert calls == []  # QR never generated for another customer's order
        finally:
            qr_mod.generate_order_qr = original
            _cleanup(db_connection, owner_id, order_id=order_id)
            _cleanup(db_connection, other_id)


class TestOrderReference:
    def _place_order(self, client, db_connection, description="Original snapshot desc"):
        user_id, email = _make_user(db_connection)
        product_id = _make_product(db_connection, price=10.00, stock=5, description=description)
        _login(client, user_id, email)
        with client.session_transaction() as sess:
            sess["cart"] = {str(product_id): 1}
        response = client.post(
            "/customer/checkout",
            data={"name": "Checkout Customer", "email": email, "address": "5 Reference Street"},
        )
        assert response.status_code == 200
        match = re.search(rb"PSK-[0-9A-F]{16}", response.data)
        assert match is not None
        cursor = db_connection.cursor()
        try:
            cursor.execute("SELECT id FROM orders WHERE user_id = %s", (user_id,))
            order_id = cursor.fetchone()[0]
        finally:
            cursor.close()
        return {
            "user_id": user_id,
            "email": email,
            "product_id": product_id,
            "order_id": order_id,
            "reference": match.group(0).decode(),
        }

    def test_checkout_reference_collision_retries_with_fresh_reference(
        self, monkeypatch, client, db_connection
    ):
        import app.customer.routes as customer_routes

        existing_ref = "PSK-AAAAAAAAAAAAAAAA"
        owner_id, _ = _make_user(db_connection, prefix="refowner")
        cursor = db_connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO orders (user_id, order_reference, total_amount, status, shipping_address) "
                "VALUES (%s, %s, %s, %s, %s)",
                (owner_id, existing_ref, "10.00", "pending", "1 Existing Street"),
            )
            db_connection.commit()
            existing_order_id = cursor.lastrowid
        finally:
            cursor.close()

        fresh_ref = "PSK-BBBBBBBBBBBBBBBB"
        generated = iter([existing_ref, fresh_ref])
        monkeypatch.setattr(
            customer_routes, "generate_order_reference", lambda: next(generated)
        )
        placed = None
        try:
            placed = self._place_order(client, db_connection)
            assert placed["reference"] == fresh_ref
            assert placed["reference"] != existing_ref
            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "SELECT order_reference FROM orders WHERE id = %s", (placed["order_id"],)
                )
                assert cursor.fetchone()[0] == fresh_ref
            finally:
                cursor.close()
        finally:
            if placed:
                _cleanup(db_connection, placed["user_id"], placed["product_id"], placed["order_id"])
            _cleanup(db_connection, owner_id, order_id=existing_order_id)

    def test_qr_summary_uses_description_snapshot_not_live_catalogue(
        self, client, db_connection
    ):
        from app.products import OrderRepository
        from app.services.qr_code import build_order_qr_text

        placed = self._place_order(client, db_connection, description="Original snapshot desc")
        try:
            cursor = db_connection.cursor()
            try:
                cursor.execute(
                    "UPDATE products SET description = %s WHERE id = %s",
                    ("Changed later desc", placed["product_id"]),
                )
                db_connection.commit()
            finally:
                cursor.close()

            repository = OrderRepository()
            order = repository.get_order_by_id(placed["order_id"])
            items = repository.get_order_items(placed["order_id"])
            text = build_order_qr_text(order, items)
            assert placed["reference"] in text
            assert "Original snapshot desc" in text
            assert "Changed later desc" not in text
        finally:
            _cleanup(db_connection, placed["user_id"], placed["product_id"], placed["order_id"])

    def test_checkout_reference_is_same_for_customer_and_admin(self, client, db_connection):
        placed = self._place_order(client, db_connection)
        try:
            with client.session_transaction() as sess:
                sess["user_role"] = "admin"
                sess["user_name"] = "Test Admin"
            detail = client.get(f"/admin/orders/{placed['order_id']}")
            assert detail.status_code == 200
            assert placed["reference"].encode() in detail.data
            listing = client.get(f"/admin/orders?query={placed['reference']}")
            assert listing.status_code == 200
            assert placed["reference"].encode() in listing.data
        finally:
            _cleanup(db_connection, placed["user_id"], placed["product_id"], placed["order_id"])
