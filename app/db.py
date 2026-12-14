
# Import os to read environment variables.
import os

# Import MySQL connector.
import mysql.connector

# Load environment variables from the .env file.
from dotenv import load_dotenv

load_dotenv()

from flask import current_app, has_app_context

# Import logging for error handling.
import logging

logger = logging.getLogger(__name__)


def get_db_connection(config: dict | None = None) -> mysql.connector.MySQLConnection:
    """
    Create a connection to the MySQL database.
    
    Args:
        config: Optional dict with keys host, user, password, database, port.
                If not provided, reads from Flask app config or environment variables.
    
    Returns:
        MySQL connection object.
    """
    if config is None:
        config = {}
    
    # Try to get config from Flask app context if available
    if has_app_context():
        app_config = current_app.config
        host = config.get('host', app_config.get('MYSQL_HOST', os.getenv("DB_HOST")))
        user = config.get('user', app_config.get('MYSQL_USER', os.getenv("DB_USER")))
        password = config.get('password', app_config.get('MYSQL_PASSWORD', os.getenv("DB_PASSWORD")))
        database = config.get('database', app_config.get('MYSQL_DB', os.getenv("DB_NAME")))
        port = config.get('port', app_config.get('MYSQL_PORT', int(os.getenv("DB_PORT", "3306"))))
    else:
        # Fallback to environment variables
        host = config.get('host', os.getenv("DB_HOST"))
        user = config.get('user', os.getenv("DB_USER"))
        password = config.get('password', os.getenv("DB_PASSWORD"))
        database = config.get('database', os.getenv("DB_NAME"))
        port = config.get('port', int(os.getenv("DB_PORT", "3306")))
    
    try:
        connection = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            database=database,
            port=port,
            autocommit=True
        )
    except mysql.connector.Error:
        logger.exception("Failed to connect to MySQL database '%s'", database)
        raise

    return connection


def get_db_connection_direct(host: str, user: str, password: str, database: str, port: int = 3306) -> mysql.connector.MySQLConnection:
    """
    Create a direct database connection without Flask app context.
    Useful for scripts and test setup.
    """
    try:
        connection = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            database=database,
            port=port,
            autocommit=True
        )
    except mysql.connector.Error:
        logger.exception("Failed to connect to MySQL database '%s'", database)
        raise
    return connection
