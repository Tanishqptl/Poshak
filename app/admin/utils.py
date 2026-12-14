# Admin utility functions.

from flask import session


def is_admin():
    """Check if current user is admin."""
    return session.get("user_role") == "admin"


def format_currency(amount):
    """Format amount as Indian Rupee (INR) currency string."""
    if amount is None:
        return "₹0.00"
    return f"₹{amount:,.2f}"


def get_stock_status(stock):
    """Get Bootstrap badge class for stock level."""
    if stock == 0:
        return "bg-danger"
    elif stock < 5:
        return "bg-warning text-dark"
    else:
        return "bg-success"


def get_stock_status_text(stock):
    """Get human-readable stock status."""
    if stock == 0:
        return "Out of Stock"
    elif stock < 5:
        return f"Low Stock ({stock})"
    else:
        return f"In Stock ({stock})"