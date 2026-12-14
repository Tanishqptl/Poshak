#!/usr/bin/env python
"""
Create the first admin account for Poshak.
Run this script once after database setup to create an admin user.

Usage:
    python create_admin.py --email admin@example.com --name "Admin Name" --password "secure_password"
    python create_admin.py  # Interactive mode
"""

import sys
import os
import argparse
import getpass

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.db import get_db_connection
from werkzeug.security import generate_password_hash


def create_admin(email: str, name: str, password: str, database: str = "poshak"):
    """Create an admin user in the database."""
    app = create_app()
    
    with app.app_context():
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        try:
            # Check if user already exists
            cursor.execute("SELECT id, email, role FROM users WHERE email = %s", (email.lower(),))
            existing = cursor.fetchone()
            
            if existing:
                if existing["role"] == "admin":
                    print(f"Admin user already exists: {existing['email']} (ID: {existing['id']})")
                    return False
                else:
                    print(f"Error: A customer account already exists with email: {email}")
                    return False
            
            # Create admin user
            password_hash = generate_password_hash(password)
            cursor.execute(
                """
                INSERT INTO users (email, password_hash, name, role)
                VALUES (%s, %s, %s, %s)
                """,
                (email.lower(), password_hash, name, "admin"),
            )
            conn.commit()
            admin_id = cursor.lastrowid
            
            print(f"Admin user created successfully!")
            print(f"  ID: {admin_id}")
            print(f"  Email: {email}")
            print(f"  Name: {name}")
            print(f"  Role: admin")
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Error creating admin: {e}")
            return False
        finally:
            cursor.close()
            conn.close()


def main():
    parser = argparse.ArgumentParser(description="Create first admin account for Poshak")
    parser.add_argument("--email", help="Admin email address")
    parser.add_argument("--name", help="Admin full name")
    parser.add_argument("--password", help="Admin password (not recommended for production)")
    parser.add_argument("--database", default="poshak", help="Database name (default: poshak)")
    
    args = parser.parse_args()
    
    # Interactive mode if arguments not provided
    if not args.email:
        print("=== Create First Admin Account ===")
        args.email = input("Email: ").strip()
        if not args.email:
            print("Error: Email is required")
            return 1
    
    if not args.name:
        args.name = input("Full Name: ").strip()
        if not args.name:
            print("Error: Name is required")
            return 1
    
    if not args.password:
        while True:
            password = getpass.getpass("Password (min 8 chars): ")
            if len(password) >= 8:
                confirm = getpass.getpass("Confirm Password: ")
                if password == confirm:
                    args.password = password
                    break
                else:
                    print("Passwords do not match. Try again.")
            else:
                print("Password must be at least 8 characters.")
    
    success = create_admin(args.email, args.name, args.password, args.database)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())