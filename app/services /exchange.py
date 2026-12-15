"""Frankfurter API client for currency rate lookups.

Provides INR -> EUR and INR -> USD conversion rates for display purposes
only. Prices in the system remain in INR (stored and charged at checkout).
No online payment gateways, PayPal, or card processing.
"""

import logging
import time
from decimal import Decimal, ROUND_HALF_UP

import requests

logger = logging.getLogger(__name__)

FRANKFURTER_API_URL = "https://api.frankfurter.app/latest"
REQUEST_TIMEOUT = 3  # seconds
CACHE_TIMEOUT = 43200  # 12 hours, in seconds
SUPPORTED_CURRENCIES = ("EUR", "USD")

# Cached rates: currency -> rate from 1 INR (e.g. {"EUR": Decimal("0.011")})
_cache: dict[str, Decimal] = {}
_cache_last_update = 0.0


def _is_cache_fresh() -> bool:
    return bool(_cache) and (time.time() - _cache_last_update) < CACHE_TIMEOUT


def get_exchange_rates() -> dict[str, Decimal] | None:
    """Fetch INR->EUR and INR->USD rates from Frankfurter, with caching.

    Returns the cached rates if fresh; otherwise fetches once. On failure,
    returns stale cached rates if available, else None (never a fake rate).
    """
    global _cache_last_update

    if _is_cache_fresh():
        return dict(_cache)

    try:
        response = requests.get(
            FRANKFURTER_API_URL,
            params={"from": "INR", "to": "EUR,USD"},
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code != 200:
            raise requests.exceptions.HTTPError(
                f"Non-200 status code: {response.status_code}"
            )
        data = response.json()
        rates = data.get("rates") or {}
        fetched: dict[str, Decimal] = {}
        for currency in SUPPORTED_CURRENCIES:
            if currency in rates:
                fetched[currency] = Decimal(str(rates[currency]))
        if not fetched:
            raise ValueError("Invalid API response format: missing rates")
        _cache.update(fetched)
        _cache_last_update = time.time()
        return dict(_cache)
    except Exception as exc:
        logger.warning("Frankfurter API error: %s", exc)
        # Do NOT poison the cache timestamp on failure; fall back to stale
        # rates if we have any, otherwise report unavailable.
        if _cache:
            return dict(_cache)
        return None


def get_exchange_rate(currency: str = "EUR") -> Decimal | None:
    """Get the INR->currency rate (1 INR = X currency), or None if unavailable."""
    rates = get_exchange_rates()
    if not rates:
        return None
    return rates.get(currency.upper())


def convert_from_inr(amount_inr, currency: str) -> Decimal | None:
    """Convert an INR amount to EUR/USD for display. None if rate unavailable."""
    if amount_inr is None:
        return None
    rate = get_exchange_rate(currency)
    if rate is None:
        return None
    converted = Decimal(str(amount_inr)) * rate
    return converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_product_price_in_eur(price_inr) -> Decimal | None:
    """Convert INR price to EUR (display-only). None if rate unavailable."""
    return convert_from_inr(price_inr, "EUR")


def get_product_price_in_usd(price_inr) -> Decimal | None:
    """Convert INR price to USD (display-only). None if rate unavailable."""
    return convert_from_inr(price_inr, "USD")
