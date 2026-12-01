"""Database setup.

SQL is the main store. SQLite for local dev/testing (academy.db),
Postgres for production — same SQLAlchemy models, just set
DATABASE_URL, e.g. postgresql://user:pass@host:5432/academy

Production guard (#5): on Render (RENDER env var set) the app refuses
to start without DATABASE_URL — otherwise it would silently use SQLite
on Render's temporary disk, which is wiped on every redeploy / spin-down
and all live data would be lost. Locally (no RENDER) SQLite is the default.
Live DB is Neon Postgres (already set in Render → Environment).
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

if os.environ.get("RENDER") and not os.environ.get("DATABASE_URL"):
    raise RuntimeError(
        "DATABASE_URL env var is required on Render. Set it to the Neon "
        "Postgres connection string in Render → Environment. Refusing to "
        "start on SQLite, whose disk is wiped on redeploy/spin-down."
    )

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./academy.db")

# SQLite needs check_same_thread=False; Postgres does not.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# pool_pre_ping: Neon scales compute to zero after 5 idle minutes; a stale
# pooled connection would otherwise fail the first query after waking.
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
