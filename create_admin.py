import getpass
import sys
from werkzeug.security import generate_password_hash
from app.extensions import db
from app import create_app
from app.models import Admin

app = create_app()

with app.app_context():
    username = input("Enter admin username: ")
    password = getpass.getpass("Enter admin password: ")
    
    if not username or len(password) < 6:
        sys.exit("Error: Username Required ! and Password must be at least 8 characters long.")
    if Admin.query.filter_by(username=username).first():
        sys.exit("Error: This Admin username already exists")

    db.session.add(Admin(username=username, password_hash=generate_password_hash(password)))
    db.session.commit()

    print("Admin user created successfully.")

