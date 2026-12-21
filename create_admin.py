
from getpass import getpass

from sqlalchemy import func

from app import create_app
from app.extensions import db
from app.models.user import User
from app.models.role import Role


app = create_app()


def create_admin():
    print("\n===== INITIAL ADMINISTRATOR SETUP =====\n")

    username = input("Administrator username: ").strip()
    email = input("Administrator email: ").strip().lower()

    password = getpass("Administrator password: ")
    confirm_password = getpass("Confirm password: ")

    if not username or not email or not password:
        print("\nAll fields are required.")
        return

    if password != confirm_password:
        print("\nPasswords do not match.")
        return

    if len(password) < 8:
        print("\nPassword must contain at least 8 characters.")
        return

    with app.app_context():

        existing_user = User.query.filter(
            db.or_(
                func.lower(User.username) == username.lower(),
                func.lower(User.email) == email
            )
        ).first()

        if existing_user:
            print("\nA user with that username or email already exists.")
            return

        admin_role = Role.query.filter(
            func.lower(Role.name) == "administrator"
        ).first()

        if not admin_role:
            admin_role = Role(
                name="Administrator",
                description="Full access to school administration."
            )
            db.session.add(admin_role)
            db.session.flush()

        admin = User(
            username=username,
            email=email,
            role_id=admin_role.id,
            is_active=True
        )

        admin.set_password(password)

        db.session.add(admin)
        db.session.commit()

        print("\nAdministrator account created successfully!")
        print(f"Username: {admin.username}")
        print(f"Email: {admin.email}")
        print(f"Role: {admin.role.name}")


if __name__ == "__main__":
    create_admin()
