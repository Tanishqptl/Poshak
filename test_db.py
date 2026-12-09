
# Import our database connection function.
from app.db import get_db_connection

# Try connecting to MySQL.
try:
    connection = get_db_connection()

    if connection.is_connected():
        print("Poshak database connected successfully!")

    connection.close()

except Exception as error:
    print("Database connection failed:", error)