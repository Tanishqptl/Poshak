"""QR code service for Poshak order confirmations.

Uses the OpenQR API (https://openqr.uk/v1/qr) to generate QR codes.
API key is read from environment variables and never exposed in frontend.
Encoded QR payloads are plain-text order summaries built from the saved
order and its item snapshots only - no customer personal data, no URLs,
and no JSON. Any failure returns None so order confirmation is never broken.
"""

import base64
import logging
import os
import secrets
import threading
from decimal import Decimal

import requests

logger = logging.getLogger(__name__)

OPENQR_API_URL = "https://openqr.uk/v1/qr"
REQUEST_TIMEOUT = 15  # seconds

# In-memory cache: order_id -> data URL (regenerated per process).
_qr_cache: dict[int, str] = {}

# Order IDs with a background generation currently in flight.
_qr_inflight: set[int] = set()
_qr_lock = threading.Lock()


def generate_order_reference() -> str:
    """Generate a random, non-sequential public order reference.

    Returns:
        Reference like "PSK-9F3AC21B04E77D10" (20 characters).
    """
    return "PSK-" + secrets.token_hex(8).upper()


def _money(value) -> str:
    return f"{Decimal(str(value)):.2f}"


def build_order_qr_text(order: dict, items: list[dict]) -> str:
    """Build the complete plain-text QR payload for a saved order.

    Uses only persisted order/item snapshots (including the snapshotted
    product description). Never reads the live catalogue, so later product
    edits cannot change an existing order's summary. Customer name, email,
    and shipping address are intentionally excluded.
    """
    reference = order.get("order_reference") or f"ORDER-{order.get('id', '')}"
    created_at = order.get("created_at")
    if created_at is None:
        date_text = ""
    elif hasattr(created_at, "strftime"):
        date_text = created_at.strftime("%Y-%m-%d %H:%M:%S")
    else:
        date_text = str(created_at)

    lines = [
        "Poshak Order Summary",
        f"Order Reference: {reference}",
        f"Date: {date_text}",
        f"Status: {order.get('status', '')}",
        "Payment: Cash on Delivery (COD)",
        "",
        "Items:",
    ]
    for index, item in enumerate(items, start=1):
        name = item.get("product_name", "")
        description = (item.get("product_description") or "").strip()
        price = Decimal(str(item.get("product_price", 0)))
        quantity = int(item.get("quantity", 0))
        subtotal = item.get("subtotal")
        if subtotal is None:
            subtotal = price * quantity
        lines.append(f"{index}. {name}")
        if description:
            lines.append(f"   Description: {description}")
        lines.append(f"   {quantity} x ₹{_money(price)} = ₹{_money(subtotal)}")
    lines.append("")
    lines.append(f"Total: ₹{_money(order.get('total_amount', 0))}")
    return "\n".join(lines)


def generate_qr_data_url(payload: str) -> str | None:
    """Generate a QR code data URL for a plain-text payload via OpenQR API.

    Args:
        payload: Plain text to encode (a complete order summary).

    Returns:
        Data URL string (e.g. "data:image/png;base64,...") or None on failure.
    """
    api_key = os.environ.get("OPENQR_API_KEY")
    if not api_key:
        logger.warning("OPENQR_API_KEY not configured - QR code unavailable")
        return None

    try:
        response = requests.post(
            OPENQR_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"data": payload, "format": "png"},
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            logger.warning(
                "OpenQR API returned non-200 status: %s", response.status_code
            )
            return None

        # Some APIs return the image bytes directly.
        content_type = response.headers.get("Content-Type", "")
        if "image" in content_type and response.content:
            encoded = base64.b64encode(response.content).decode("ascii")
            return f"data:image/png;base64,{encoded}"

        data = response.json()
        qr_url = data.get("qr_url") or data.get("url") or data.get("image")
        if not qr_url:
            logger.warning("OpenQR API response missing QR URL")
            return None

        if qr_url.startswith("data:"):
            return qr_url

        if qr_url.startswith("http"):
            img_response = requests.get(qr_url, timeout=REQUEST_TIMEOUT)
            if img_response.status_code == 200 and img_response.content:
                encoded = base64.b64encode(img_response.content).decode("ascii")
                return f"data:image/png;base64,{encoded}"
            logger.warning(
                "OpenQR QR image fetch failed: %s", img_response.status_code
            )
            return None

        return None
    except Exception as exc:  # network, timeout, malformed JSON, etc.
        logger.warning("OpenQR API call failed: %s", exc)
        return None


def generate_order_qr(order_id: int, order: dict | None = None, items: list[dict] | None = None) -> str | None:
    """Generate (or return cached) QR code data URL for a saved order.

    The QR encodes the complete plain-text summary built from the saved
    order and its item snapshots. When ``order``/``items`` are not supplied
    they are loaded from the database by ``order_id``.

    Args:
        order_id: Internal order ID (cache key / DB lookup).
        order: Optional saved-order dict (mainly for tests).
        items: Optional saved-item dicts (mainly for tests).

    Returns:
        Data URL string or None if generation fails.
    """
    cached = _qr_cache.get(order_id)
    if cached:
        return cached

    if order is None:
        try:
            from app.products import OrderRepository

            repository = OrderRepository()
            order = repository.get_order_by_id(order_id)
            if order is None:
                logger.warning("QR generation skipped: order %s not found", order_id)
                return None
            if items is None:
                items = repository.get_order_items(order_id)
        except Exception as exc:
            logger.warning("QR generation failed loading order %s: %s", order_id, exc)
            return None

    payload = build_order_qr_text(order, items or [])
    data_url = generate_qr_data_url(payload)
    if data_url:
        _qr_cache[order_id] = data_url
    return data_url


def get_cached_qr(order_id: int) -> str | None:
    """Get cached QR code for an order if previously generated."""
    return _qr_cache.get(order_id)


def start_order_qr_generation(order_id: int) -> bool:
    """Start background QR generation for an order without blocking.

    OpenQR responses can take tens of seconds, so generation runs in a
    daemon thread and populates the cache on completion. Duplicate starts
    for the same order are ignored while a generation is in flight.

    Returns:
        True if a new background generation was started, else False
        (already cached or already in flight).
    """
    with _qr_lock:
        if order_id in _qr_cache or order_id in _qr_inflight:
            return False
        _qr_inflight.add(order_id)

    def _worker() -> None:
        try:
            result = generate_order_qr(order_id)
            if result:
                with _qr_lock:
                    _qr_cache[order_id] = result
        finally:
            with _qr_lock:
                _qr_inflight.discard(order_id)

    threading.Thread(target=_worker, daemon=True).start()
    return True
