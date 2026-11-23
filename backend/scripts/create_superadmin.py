"""Provision a platform Super Admin account.

Run from the backend directory:

    python -m scripts.create_superadmin --email admin@example.com --full-name "Admin"

The password is read interactively and is never passed on the command line.
"""

import argparse
import getpass
import sys

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User, UserRole
from app.services.user_service import get_user_by_email


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or promote a Super Admin.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    args = parser.parse_args()

    password = getpass.getpass("Password: ")
    confirmation = getpass.getpass("Confirm password: ")

    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    if len(password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        existing = get_user_by_email(db, args.email)
        if existing is not None:
            if existing.role == UserRole.SUPER_ADMIN:
                print("That user is already a Super Admin.")
                return 0

            existing.role = UserRole.SUPER_ADMIN
            db.commit()
            print("Promoted the existing user to Super Admin.")
            return 0

        user = User(
            full_name=args.full_name.strip(),
            email=args.email.strip().lower(),
            hashed_password=hash_password(password),
            role=UserRole.SUPER_ADMIN,
        )
        db.add(user)
        db.commit()
        print("Super Admin created.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
