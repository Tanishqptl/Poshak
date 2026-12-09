
# Import os to read environment variables.
import os

# Import MySQL connector.
import mysql.connector

# Load environment variables from the .env file.
from dotenv import load_dotenv

load_dotenv()


# Create a function to connect to our MySQL database.
def get_db_connection():

    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        port=int(os.getenv("DB_PORT", "3306"))
    )

    return connection
