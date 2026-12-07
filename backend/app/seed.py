import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.main import hasher
from app.models import Account, Institution, Membership


def main():
    password = os.environ["BOOTSTRAP_PASSWORD"]
    if len(password) < 12:
        raise SystemExit("BOOTSTRAP_PASSWORD must be at least 12 characters")
    email = os.environ["BOOTSTRAP_EMAIL"].strip().lower()
    with Session(engine) as db, db.begin():
        if db.scalar(select(Account.id).where(Account.email == email)):
            return
        school = Institution(name=os.getenv("BOOTSTRAP_SCHOOL", "Vedhansh Educational Institutions"))
        account = Account(email=email, name=os.getenv("BOOTSTRAP_NAME", "School Administrator"),
                          password_hash=hasher.hash(password))
        db.add_all([school, account])
        db.flush()
        db.add(Membership(account_id=account.id, institution_id=school.id, role="school_admin"))


if __name__ == "__main__":
    main()
