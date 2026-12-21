from sqlalchemy import text
from app import create_app
from app.extensions import db

app = create_app()

with app.app_context():
    try:
        db.session.execute(text("SELECT 1"))
        print("Database connection successful!")
    except Exception as error:
        print("Database connection failed!")
        print(error)