"""Create a new administrator or promote an existing account from a local console."""

import argparse
from getpass import getpass
import re

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models.auth import User
from app.models.student_profile import StudentProfile

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def reset_password(user: User, password: str) -> None:
    if not 10 <= len(password) <= 128:
        raise ValueError("Password must be between 10 and 128 characters.")
    user.password_hash = generate_password_hash(password, method="scrypt")
    for auth_session in list(user.auth_sessions):
        db.session.delete(auth_session)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email address for the administrator account")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="set a new password privately and revoke the account's existing sessions",
    )
    args = parser.parse_args()
    email = args.email.strip().casefold()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        parser.error("Enter a valid email address.")

    app = create_app()
    with app.app_context():
        user = db.session.scalar(select(User).where(User.email == email))
        if user is not None:
            user.is_admin = True
            if args.reset_password:
                password = getpass("Set new administrator password: ")
                if not 10 <= len(password) <= 128:
                    parser.error("Password must be between 10 and 128 characters.")
                if password != getpass("Confirm new administrator password: "):
                    parser.error("Passwords do not match.")
                reset_password(user, password)
                db.session.commit()
                print(f"Administrator password reset for account ID {user.id}; existing sessions were revoked.")
                return
            db.session.commit()
            print(f"Administrator access is enabled for account ID {user.id}.")
            return

        if args.reset_password:
            parser.error("No account exists for that email address.")

        full_name = input("Administrator display name: ").strip()
        if not 1 <= len(full_name) <= 120:
            parser.error("Display name must be between 1 and 120 characters.")

        password = getpass("Set administrator password: ")
        if not 10 <= len(password) <= 128:
            parser.error("Password must be between 10 and 128 characters.")
        if password != getpass("Confirm administrator password: "):
            parser.error("Passwords do not match.")

        user = User(
            email=email,
            password_hash=generate_password_hash(password, method="scrypt"),
            is_admin=True,
        )
        user.profile = StudentProfile(display_name=full_name)
        db.session.add(user)
        db.session.commit()
        print(f"Administrator account created with ID {user.id}.")


if __name__ == "__main__":
    main()
