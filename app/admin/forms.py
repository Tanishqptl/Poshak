# Admin forms for product and category management.
# Uses WTForms for validation and CSRF protection.

from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, DecimalField, IntegerField, SelectField, SubmitField, HiddenField, BooleanField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, URL, ValidationError, InputRequired


class ProductForm(FlaskForm):
    """Form for creating and editing products."""
    
    # Hidden field for product ID (used in edit mode).
    id = HiddenField("Product ID")
    
    # Product name - required, max 255 chars.
    name = StringField(
        "Product Name",
        validators=[
            DataRequired(message="Product name is required."),
            Length(max=255, message="Product name must be 255 characters or less.")
        ],
        render_kw={"class": "form-control", "placeholder": "Enter product name"}
    )
    
    # Category - required, selected from existing categories or new entry.
    category = SelectField(
        "Category",
        coerce=str,
        choices=[("", "Select Category")],  # Default empty choice
        validators=[DataRequired(message="Category is required.")],
        render_kw={"class": "form-select"}
    )
    
    # Description - optional, text area.
    description = TextAreaField(
        "Description",
        validators=[
            Optional(),
            Length(max=2000, message="Description must be 2000 characters or less.")
        ],
        render_kw={"class": "form-control", "rows": 4, "placeholder": "Enter product description"}
    )
    
    # Price - required, positive decimal with 2 decimal places.
    price = DecimalField(
        "Price (€)",
        places=2,
        validators=[
            InputRequired(message="Price is required."),
            NumberRange(min=0.01, message="Price must be greater than 0.")
        ],
        render_kw={"class": "form-control", "placeholder": "0.00", "step": "0.01"}
    )
    
    # Stock - required, non-negative integer.
    stock = IntegerField(
        "Stock Quantity",
        validators=[
            InputRequired(message="Stock quantity is required."),
            NumberRange(min=0, message="Stock cannot be negative.")
        ],
        render_kw={"class": "form-control", "placeholder": "0", "min": "0"}
    )
    
    # Image URL - optional, must be a valid URL when provided.
    image_url = StringField(
        "Image URL",
        validators=[
            Optional(),
            Length(max=500, message="Image URL must be 500 characters or less."),
            URL(message="Please enter a valid URL (e.g. https://example.com/image.jpg).")
        ],
        render_kw={"class": "form-control", "placeholder": "https://example.com/image.jpg"}
    )
    
    # Active status - checkbox.
    is_active = BooleanField(
        "Product is Active",
        render_kw={"class": "form-check-input"}
    )
    
    # Submit button.
    submit = SubmitField("Save Product", render_kw={"class": "btn btn-primary"})


class CategoryForm(FlaskForm):
    """Form for creating and editing categories."""
    
    id = HiddenField("Category ID")
    
    name = StringField(
        "Category Name",
        validators=[
            DataRequired(message="Category name is required."),
            Length(max=100, message="Category name must be 100 characters or less.")
        ],
        render_kw={"class": "form-control", "placeholder": "Enter category name"}
    )
    
    description = TextAreaField(
        "Description",
        validators=[
            Optional(),
            Length(max=500, message="Description must be 500 characters or less.")
        ],
        render_kw={"class": "form-control", "rows": 3, "placeholder": "Enter category description"}
    )
    
    image_url = StringField(
        "Image URL",
        validators=[
            Optional(),
            Length(max=500, message="Image URL must be 500 characters or less."),
            URL(message="Please enter a valid URL (e.g. https://example.com/category.jpg).")
        ],
        render_kw={"class": "form-control", "placeholder": "https://example.com/category.jpg"}
    )
    
    is_active = SelectField(
        "Status",
        choices=[("1", "Active"), ("0", "Inactive")],
        coerce=int,
        validators=[DataRequired()],
        render_kw={"class": "form-select"}
    )
    
    submit = SubmitField("Save Category", render_kw={"class": "btn btn-primary"})


class StockAdjustmentForm(FlaskForm):
    """Form for adjusting product stock levels."""
    
    product_id = HiddenField("Product ID")
    
    product_name = StringField(
        "Product Name",
        validators=[DataRequired()],
        render_kw={"class": "form-control", "readonly": True}
    )
    
    current_stock = IntegerField(
        "Current Stock",
        validators=[DataRequired(), NumberRange(min=0)],
        render_kw={"class": "form-control", "readonly": True}
    )
    
    adjustment = IntegerField(
        "Stock Adjustment",
        validators=[
            DataRequired(message="Adjustment amount is required."),
            NumberRange(min=-9999, max=9999, message="Adjustment must be between -9999 and 9999.")
        ],
        render_kw={"class": "form-control", "placeholder": "Enter positive or negative number"}
    )
    
    reason = StringField(
        "Reason for Adjustment",
        validators=[
            DataRequired(message="Reason is required."),
            Length(max=255, message="Reason must be 255 characters or less.")
        ],
        render_kw={"class": "form-control", "placeholder": "e.g., New shipment, Damaged goods, Inventory count"}
    )
    
    submit = SubmitField("Adjust Stock", render_kw={"class": "btn btn-primary"})


class SearchForm(FlaskForm):
    """Form for searching and filtering products."""
    
    query = StringField(
        "Search",
        validators=[Optional(), Length(max=100)],
        render_kw={"class": "form-control", "placeholder": "Search products..."}
    )
    
    category = SelectField(
        "Category",
        coerce=str,
        choices=[("", "All Categories")],  # Default empty choice
        validators=[Optional()],
        render_kw={"class": "form-select"}
    )
    
    status = SelectField(
        "Status",
        choices=[("", "All"), ("1", "Active"), ("0", "Inactive")],
        coerce=str,
        validators=[Optional()],
        render_kw={"class": "form-select"}
    )
    
    stock_filter = SelectField(
        "Stock",
        choices=[("", "All"), ("in_stock", "In Stock"), ("low_stock", "Low Stock (< 5)"), ("out_of_stock", "Out of Stock")],
        coerce=str,
        validators=[Optional()],
        render_kw={"class": "form-select"}
    )
    
    submit = SubmitField("Filter", render_kw={"class": "btn btn-outline-primary"})