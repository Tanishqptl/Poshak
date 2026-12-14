"""OpenAI API client for Poshak customer support.

Provides customer support via OpenAI Responses API.
Handles fallback when OpenAI is unavailable, and gracefully degrades functionality.
Never exposes API keys or customer data to the browser.
"""

import os
import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# OpenAI API configuration
OPENAI_API_BASE = "https://api.openai.com/v1"
MODEL_NAME = "gpt-4o-mini"
MAX_TOKENS = 500
MAX_INPUT_TOKENS = 4096

# Fallback responses for when OpenAI is unavailable
FALLBACK_MESSAGES = {
    "greeting": "Welcome to Poshak customer support!",
    "product_unknown": "We don't have information about this product yet.",
    "delivery": "Delivery information is available once an order is placed.",
    "refund": "Refund processing times vary. Please contact customer service.",
    "general": "Our customer support team is available during business hours."
}

def get_support_response(message: str, customer_name: str = "", customer_role: str = "customer") -> str:
    """Get a customer support response using OpenAI.
    
    Args:
        message: The user's question or request.
        customer_name: The customer's name (from session).
        customer_role: The user's role (customer or admin).
    
    Returns:
        Support response text.
    """
    # Check if OpenAI is available
    if not os.environ.get("OPENAI_API_KEY"):
        return _get_fallback_response(message)
    
    try:
        # Prepare the conversation history
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ]
        
        # Call OpenAI Responses API
        response = openai_responses.create(
            model="gpt-4o-mini",
            instructions=SYSTEM_PROMPT,
            input=message,
            temperature=0.3,
            max_tokens=500
        )
        
        return response_text.strip()
    
    except Exception as e:
        logger.error(f"OpenAI API error: {exc}")
        return _get_fallback_response(message)


def _get_fallback_response(message: str) -> str:
    """Provide a fallback response when OpenAI is unavailable."""
    message_lower = message.lower()
    
    if "order" in message_lower and "track" in message_lower:
        return "You can track your order status through your customer account. Contact customer service for detailed order status."
    
    if "refund" in message_lower:
        return "Refunds are processed within 5-7 business days after an item is returned. Contact customer service for specific timing."
    
    if "register" in message_lower:
        return "Please visit /auth/register to create a new account."
    
    if "login" in message_lower:
        return "Use /auth/login to access your account."
    
    return "I'm here to help with customer support questions about Poshak products and services. Please ask your question!"


class OpenAIClient:
    """Singleton class for OpenAI API interactions."""
    
    _cache = {}
    _last_request_time = 0
    MIN_REQUEST_INTERVAL = 0.5  # seconds between API calls
    
    @classmethod
    def get_support_response(cls, message: str) -> str:
        """Get a support response from OpenAI.
        
        Args:
            message: The user's question or request.
        
        Returns:
            Support response text.
        """
        # Input validation
        if not message or not message.strip():
            return "Please provide a question or topic."
        
        # Limit message length to prevent abuse
        if len(message) > 1000:
            return "Please keep your message under 1000 characters."
        
        # Use the OpenAI Responses API
        response = _call_openai_api(messages=message)
        
        if response is None:
            return _get_fallback_response(message)
        
        return response