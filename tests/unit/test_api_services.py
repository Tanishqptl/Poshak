"""Unit tests for external API services (all HTTP mocked, no network).

Covers OpenQR (qr_code), Frankfurter (exchange), and Gemini (gemini).
"""

from decimal import Decimal
import re
import time

import pytest
import requests

import app.services.exchange as exchange_mod
import app.services.gemini as gemini_mod
import app.services.qr_code as qr_mod


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, content=b"", headers=None):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.content = content
        self.headers = headers or {}

    def json(self):
        return self._json_data


@pytest.fixture(autouse=True)
def reset_caches():
    exchange_mod._cache.clear()
    exchange_mod._cache_last_update = 0
    qr_mod._qr_cache.clear()
    qr_mod._qr_inflight.clear()
    gemini_mod._cache["responses"] = {}
    yield
    exchange_mod._cache.clear()
    exchange_mod._cache_last_update = 0
    qr_mod._qr_cache.clear()
    qr_mod._qr_inflight.clear()
    gemini_mod._cache["responses"] = {}


# ---------------- Frankfurter / exchange ----------------


def test_exchange_fetches_eur_and_usd_from_inr(monkeypatch):
    captured = {}

    def fake_get(url, params=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        captured["timeout"] = timeout
        return FakeResponse(200, {"rates": {"EUR": 0.011, "USD": 0.012}})

    monkeypatch.setattr(exchange_mod.requests, "get", fake_get)

    assert exchange_mod.get_product_price_in_eur(Decimal("1000")) == Decimal("11.00")
    assert exchange_mod.get_product_price_in_usd(Decimal("1000")) == Decimal("12.00")
    assert captured["params"] == {"from": "INR", "to": "EUR,USD"}


def test_exchange_failure_returns_none_not_zero(monkeypatch):
    def fake_get(*args, **kwargs):
        raise requests.exceptions.ConnectionError("network down")

    monkeypatch.setattr(exchange_mod.requests, "get", fake_get)

    assert exchange_mod.get_product_price_in_eur(Decimal("1000")) is None
    assert exchange_mod.get_product_price_in_usd(Decimal("1000")) is None
    assert exchange_mod.convert_from_inr(Decimal("1000"), "EUR") is None


def test_exchange_non_200_returns_none(monkeypatch):
    monkeypatch.setattr(
        exchange_mod.requests, "get", lambda *a, **k: FakeResponse(503)
    )
    assert exchange_mod.get_exchange_rate("EUR") is None


def test_exchange_uses_cache(monkeypatch):
    calls = {"count": 0}

    def fake_get(*args, **kwargs):
        calls["count"] += 1
        return FakeResponse(200, {"rates": {"EUR": 0.01, "USD": 0.012}})

    monkeypatch.setattr(exchange_mod.requests, "get", fake_get)
    exchange_mod.get_product_price_in_eur(Decimal("500"))
    exchange_mod.get_product_price_in_usd(Decimal("500"))
    exchange_mod.get_product_price_in_eur(Decimal("500"))
    assert calls["count"] == 1


# ---------------- OpenQR / qr_code ----------------


def _fake_order(order_id=42, reference="PSK-0123456789ABCDEF"):
    return {
        "id": order_id,
        "order_reference": reference,
        "total_amount": Decimal("1998.00"),
        "status": "pending",
        "created_at": "2026-12-14 10:00:00",
        "customer_name": "Secret Customer",
        "customer_email": "secret@example.com",
        "shipping_address": "Secret Address 1",
    }


FAKE_ITEMS = [
    {
        "product_name": "Cotton Kurti",
        "product_description": "Handwoven cotton kurti",
        "product_price": Decimal("999.00"),
        "quantity": 2,
    }
]

EXPECTED_QR_TEXT = (
    "Poshak Order Summary\n"
    "Order Reference: PSK-0123456789ABCDEF\n"
    "Date: 2026-12-14 10:00:00\n"
    "Status: pending\n"
    "Payment: Cash on Delivery (COD)\n"
    "\n"
    "Items:\n"
    "1. Cotton Kurti\n"
    "   Description: Handwoven cotton kurti\n"
    "   2 x ₹999.00 = ₹1998.00\n"
    "\n"
    "Total: ₹1998.00"
)


def test_generate_order_reference_format_and_uniqueness():
    refs = {qr_mod.generate_order_reference() for _ in range(200)}
    assert len(refs) == 200
    for ref in refs:
        assert re.fullmatch(r"PSK-[0-9A-F]{16}", ref)
        assert len(ref) == 20


def test_build_order_qr_text_complete_summary_without_pii():
    text = qr_mod.build_order_qr_text(_fake_order(), FAKE_ITEMS)
    assert text == EXPECTED_QR_TEXT
    assert "Secret Customer" not in text
    assert "secret@example.com" not in text
    assert "Secret Address" not in text


def test_build_order_qr_text_legacy_item_without_description():
    import datetime

    order = _fake_order(9, "PSK-AAAAAAAAAAAAAAAA")
    order["created_at"] = datetime.datetime(2026, 1, 2, 3, 4, 5)
    items = [
        {
            "product_name": "Legacy Item",
            "product_description": None,
            "product_price": Decimal("10.50"),
            "quantity": 3,
        }
    ]
    text = qr_mod.build_order_qr_text(order, items)
    assert "Date: 2026-01-02 03:04:05" in text
    assert "Description:" not in text
    assert "3 x ₹10.50 = ₹31.50" in text


def test_qr_no_api_key_returns_none(monkeypatch):
    monkeypatch.delenv("OPENQR_API_KEY", raising=False)
    assert qr_mod.generate_qr_data_url("plain text payload") is None
    assert qr_mod.generate_order_qr(42, order=_fake_order(), items=FAKE_ITEMS) is None


def test_qr_success_encodes_complete_order_summary(monkeypatch):
    monkeypatch.setenv("OPENQR_API_KEY", "test-key")
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse(200, {"qr_url": "https://example.com/qr.png"})

    def fake_get(url, timeout=None):
        return FakeResponse(200, content=b"\x89PNG-fake-bytes")

    monkeypatch.setattr(qr_mod.requests, "post", fake_post)
    monkeypatch.setattr(qr_mod.requests, "get", fake_get)

    result = qr_mod.generate_order_qr(42, order=_fake_order(), items=FAKE_ITEMS)

    assert captured["json"] == {"data": EXPECTED_QR_TEXT, "format": "png"}
    assert captured["timeout"] == qr_mod.REQUEST_TIMEOUT == 15
    assert result.startswith("data:image/png;base64,")


def test_qr_data_url_response_passthrough(monkeypatch):
    monkeypatch.setenv("OPENQR_API_KEY", "test-key")
    monkeypatch.setattr(
        qr_mod.requests,
        "post",
        lambda *a, **k: FakeResponse(200, {"url": "data:image/png;base64,ABC"}),
    )
    assert qr_mod.generate_qr_data_url("summary text") == "data:image/png;base64,ABC"


def test_qr_api_error_returns_none(monkeypatch):
    monkeypatch.setenv("OPENQR_API_KEY", "test-key")
    monkeypatch.setattr(
        qr_mod.requests, "post", lambda *a, **k: FakeResponse(500)
    )
    assert qr_mod.generate_order_qr(7, order=_fake_order(7), items=[]) is None


def test_qr_network_exception_returns_none(monkeypatch):
    monkeypatch.setenv("OPENQR_API_KEY", "test-key")

    def boom(*args, **kwargs):
        raise requests.exceptions.Timeout("slow")

    monkeypatch.setattr(qr_mod.requests, "post", boom)
    assert qr_mod.generate_order_qr(8, order=_fake_order(8), items=[]) is None


def test_qr_result_is_cached(monkeypatch):
    monkeypatch.setenv("OPENQR_API_KEY", "test-key")
    calls = {"count": 0}

    def fake_post(*args, **kwargs):
        calls["count"] += 1
        return FakeResponse(200, {"qr_url": "data:image/png;base64,XYZ"})

    monkeypatch.setattr(qr_mod.requests, "post", fake_post)
    first = qr_mod.generate_order_qr(5, order=_fake_order(5), items=[])
    second = qr_mod.generate_order_qr(5, order=_fake_order(5), items=[])
    assert first == second == "data:image/png;base64,XYZ"
    assert calls["count"] == 1


def test_qr_background_generation_dedupes_and_caches(monkeypatch):
    calls = {"count": 0}

    def fake_generate(order_id):
        calls["count"] += 1
        time.sleep(0.2)  # simulate slow generation so the second start dedupes
        return "data:image/png;base64,BG"

    monkeypatch.setattr(qr_mod, "generate_order_qr", fake_generate)

    assert qr_mod.start_order_qr_generation(77) is True
    assert qr_mod.start_order_qr_generation(77) is False  # already in flight
    for _ in range(60):
        if qr_mod.get_cached_qr(77):
            break
        time.sleep(0.05)
    assert qr_mod.get_cached_qr(77) == "data:image/png;base64,BG"
    assert calls["count"] == 1
    assert qr_mod.start_order_qr_generation(77) is False  # already cached


# ---------------- Gemini / gemini ----------------


class FakeGeminiResponse:
    def __init__(self, text):
        self.text = text


def _install_fake_gemini(monkeypatch, captured, reply_text="  We support COD.  "):
    """Replace genai.Client with a fake recording generate_content calls."""

    class FakeModels:
        def generate_content(self, model=None, contents=None, config=None):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            captured["count"] = captured.get("count", 0) + 1
            return FakeGeminiResponse(reply_text)

    class FakeClient:
        def __init__(self, api_key=None):
            captured["api_key"] = api_key
            self.models = FakeModels()

    monkeypatch.setattr(gemini_mod.genai, "Client", FakeClient)


def test_gemini_call_payload_and_timeout(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    captured = {}
    _install_fake_gemini(monkeypatch, captured)

    result = gemini_mod._call_gemini("Do you support COD?")

    assert result == "We support COD."
    assert captured["api_key"] == "test-key"
    assert gemini_mod.DEFAULT_MODEL == "gemini-3.5-flash-lite"
    assert captured["model"] == gemini_mod.DEFAULT_MODEL
    assert captured["contents"] == "Do you support COD?"
    assert captured["config"].system_instruction == gemini_mod.SYSTEM_PROMPT
    assert captured["config"].temperature == 0.3
    assert captured["config"].max_output_tokens == 500
    assert captured["config"].http_options.timeout == gemini_mod.REQUEST_TIMEOUT * 1000


def test_gemini_empty_text_returns_none(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    captured = {}
    _install_fake_gemini(monkeypatch, captured, reply_text=None)
    assert gemini_mod._call_gemini("hi") is None


def test_gemini_exception_returns_none(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    class BoomModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("provider unavailable")

    class BoomClient:
        def __init__(self, api_key=None):
            self.models = BoomModels()

    monkeypatch.setattr(gemini_mod.genai, "Client", BoomClient)
    assert gemini_mod._call_gemini("hi") is None


def test_gemini_no_key_returns_none(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert gemini_mod._call_gemini("hi") is None


def test_gemini_response_is_cached(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    captured = {}
    _install_fake_gemini(monkeypatch, captured, reply_text="Cached answer")
    first = gemini_mod.get_support_response("Cash on delivery?")
    second = gemini_mod.get_support_response("Cash on delivery?")
    assert first == second == "Cached answer"
    assert captured["count"] == 1


def test_gemini_no_key_uses_fallback(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = gemini_mod.get_support_response("How do I track my order?")
    assert response
    assert gemini_mod.is_available() is False


def test_gemini_is_available_and_model_override(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert gemini_mod.is_available() is False
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert gemini_mod.is_available() is True
    monkeypatch.setenv("GEMINI_MODEL", "custom-flash-model")
    assert gemini_mod._get_model() == "custom-flash-model"
