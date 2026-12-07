"""Rotate an account password from a trusted server terminal."""
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.main import hasher
from app.models import Account, LoginSession


def main():
    email = input("Account email: ").strip().lower()
    password = getpass("New password: ")
    if not 12 <= len(password) <= 256:
        raise SystemExit("Use a password between 12 and 256 characters.")
    if password != getpass("Confirm new password: "):
        raise SystemExit("Passwords did not match.")

    with Session(engine) as db, db.begin():
        account = db.scalar(select(Account).where(Account.email == email).with_for_update())
        if not account:
            raise SystemExit("Account not found.")
        account.password_hash = hasher.hash(password)
        db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    print("Password updated and existing sessions revoked.")


if __name__ == "__main__":
    main()
