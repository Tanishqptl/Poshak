"""Google Gemini API client for Poshak customer support.

Provides answers about products, ordering, delivery, and COD.
Uses the official google-genai SDK against the Gemini Developer API
(not Vertex AI) with proper error handling and caching.
API key is read from GEMINI_API_KEY - never exposed in frontend.
"""

import hashlib
import logging
import os
import time
from typing import Optional

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# Configuration
CACHE_TIMEOUT = 300  # 5 minutes cache
REQUEST_TIMEOUT = 15  # seconds

# Current free-tier eligible Flash model (verified against Google's Gemini
# Developer API pricing page, Dec 2026: gemini-3.5-flash-lite Standard tier
# is "Free of charge"; live-verified successfully after gemini-3.8-flash
# returned HTTP 503 on free-tier capacity). Override with GEMINI_MODEL if
# Google retires it.
DEFAULT_MODEL = "gemini-3.5-flash-lite"

# Cache storage: message hash -> (response, timestamp)
_cache = {
    "responses": {},
    "last_update": 0,
}

# System prompt for the support assistant
SYSTEM_PROMPT = """You are a helpful customer support assistant for Poshak e-commerce.
Answer questions about products, ordering, delivery, and COD only.
Never invent product prices, stock availability, or order statuses.
Always use verified application data for those answers.
Keep responses concise and helpful.
Never mention you are an AI or use terms like "as an AI language model".
Always answer about Poshak products and policies.

COD (Cash on Delivery) is the only payment method.
No online payments, PayPal, or card processing is supported.
"""


def _get_model() -> str:
    """Return the configured Gemini model (env override or default)."""
    return os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def _get_cache_key(message: str) -> str:
    """Generate a stable cache key for the message."""
    return hashlib.sha256(message.encode("utf-8")).hexdigest()


def _is_cache_stale() -> bool:
    """Check if cached response is stale."""
    return time.time() - _cache["last_update"] > CACHE_TIMEOUT


def _call_gemini(message: str) -> Optional[str]:
    """Call the Gemini Developer API via the google-genai SDK.

    Handles API errors gracefully without exposing API keys.
    Returns the reply text, or None on any failure.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=_get_model(),
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.3,
                max_output_tokens=500,
                http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT * 1000),
            ),
        )
        text = getattr(response, "text", None)
        if not text:
            return None
        return text.strip()
    except Exception as exc:
        logger.warning("Gemini API call failed: %s", exc)
        return None


def _get_cached_response(message_hash: str) -> Optional[str]:
    """Get cached response if available and fresh (per-entry timestamp)."""
    entry = _cache["responses"].get(message_hash)
    if entry is None:
        return None
    response, cached_at = entry
    if time.time() - cached_at < CACHE_TIMEOUT:
        return response
    return None


def _set_cached_response(message_hash: str, response: str) -> None:
    """Cache a response with its own timestamp."""
    _cache["responses"][message_hash] = (response, time.time())
    _cache["last_update"] = time.time()


def get_support_response(message: str) -> str:
    """Get a support response from Gemini, with fallback messages.

    Args:
        message: The user's question or request.

    Returns:
        Support response text, or an honest fallback message if API is unavailable.
        Never invent product prices, stock, delivery times, refund rules, or order
        information.
    """
    message_hash = _get_cache_key(message)
    cached = _get_cached_response(message_hash)
    if cached:
        return cached

    if not os.environ.get("GEMINI_API_KEY"):
        return _get_fallback_response(message)

    response = _call_gemini(message)

    if response:
        _set_cached_response(message_hash, response)
        return response

    return _get_fallback_response(message)


def _get_fallback_response(message: str) -> str:
    """Provide honest fallback response when API is unavailable.

    Never invents delivery times, refund policies, stock levels,
    or order statuses. Only directs to verified application pages.
    """
    message_lower = message.lower()

    # Only provide generic, safe guidance that does not invent policies
    if "order" in message_lower or "track" in message_lower:
        return "Please check your order confirmation email for order details. If you need help, contact Poshak customer support."
    if "delivery" in message_lower or "shipping" in message_lower:
        return "Delivery information is available on your order confirmation page."
    if "product" in message_lower:
        return "Please check the product details page for product information."
    if "cart" in message_lower:
        return "Your cart items are available on the cart page."
    if "login" in message_lower or "register" in message_lower:
        return "Customer login and registration are available at /auth/login and /auth/register."

    return "I'm sorry, I can't help with that right now. Please try again later or contact Poshak customer support directly."


def is_available() -> bool:
    """Check if the Gemini API is configured and available."""
    return bool(os.environ.get("GEMINI_API_KEY"))
