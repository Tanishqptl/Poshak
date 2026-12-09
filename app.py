
# Import the function that creates our Flask application.
from app import create_app


# Create the Flask application.
app = create_app()


# Check whether this file is being executed directly.
if __name__ == "__main__":

    # Start the Flask development server.
    # debug=True automatically reloads the server when code changes.
    app.run(debug=True)
