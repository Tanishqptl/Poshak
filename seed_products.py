
# Import the Product class and ProductRepository.
from app.products import Product, ProductRepository


# Create an object to manage database products.
repository = ProductRepository()


# Sample products for the Poshak online store.
sample_products = [
    Product(
        name="Red Laddu Gopal Dress",
        category="Laddu Gopal Clothing",
        description="Beautiful red traditional dress for Laddu Gopal idols.",
        price=299.00,
        stock=10
    ),
    Product(
        name="Yellow Krishna Dhoti",
        category="Krishna Clothing",
        description="Traditional yellow dhoti for Krishna idols.",
        price=199.00,
        stock=15
    ),
    Product(
        name="Blue Designer Idol Dress",
        category="Idol Clothing",
        description="Decorative blue outfit for Hindu idols.",
        price=349.00,
        stock=8
    )
]


# Save each sample product in MySQL.
for product in sample_products:
    repository.add_product(product)

print("Sample products added successfully!")
