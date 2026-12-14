"""Create an agent/admin account (public registration only creates customers).

Usage (from backend/):
    python -m app.create_user --email agent@example.com --password "Agent123!" --name "Demo Agent" --role agent
"""

import argparse
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Role, User
from app.security import hash_password


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--email", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--role", choices=[r.value for r in Role], default="agent")
    a = p.parse_args()

    if len(a.password) < 8:
        print("Password must be at least 8 characters", file=sys.stderr)
        return 1
    try:
        email = validate_email(a.email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        print(f"Invalid email: {exc}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email)):
            print(f"User {email} already exists", file=sys.stderr)
            return 1
        db.add(User(email=email, hashed_password=hash_password(a.password), full_name=a.name, role=Role(a.role)))
        db.commit()
    print(f"Created {a.role} {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
