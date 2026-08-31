from app import app
from extensions import db
from models import User


email = input("Enter the email of the user to make admin: ")


with app.app_context():

    user = User.query.filter_by(email=email).first()

    if user is None:

        print("User not found.")

    else:

        user.role = "admin"

        db.session.commit()

        print(f"{user.full_name} is now an admin.")