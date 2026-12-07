import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

engine = create_engine(
    os.getenv("DATABASE_URL", "postgresql+psycopg://vedhansh:development@localhost:5432/vedhansh"),
    pool_pre_ping=True,
)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_sqlite_references(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


def get_db():
    with Session(engine) as session:
        yield session
