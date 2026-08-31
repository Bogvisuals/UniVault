from app import app, db

with app.app_context():
    db.session.execute(
        db.text(
            "ALTER TABLE users ADD COLUMN profile_picture VARCHAR(255)"
        )
    )
    db.session.commit()

print("profile_picture column added successfully!")
