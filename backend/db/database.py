"""
SQLAlchemy database setup + session management.
Uses SQLite for local dev; swap DATABASE_URL for PostgreSQL in production.
"""
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "screw_conveyor.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.resolve().as_posix()}")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _ensure_columns():
    """Add any model columns missing from existing tables.

    create_all() never ALTERs an existing table, so a database created from an
    older schema is missing newer columns (e.g. motors.rpm_60hz), which then
    500s every query on that table. Add each missing column in place —
    nullable, data preserved — so older DBs self-heal on startup."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                coltype = col.type.compile(dialect=engine.dialect)
                conn.execute(text(
                    f'ALTER TABLE "{table.name}" '
                    f'ADD COLUMN "{col.name}" {coltype}'))


def initialize_db():
    Base.metadata.create_all(bind=engine)
    _ensure_columns()

    from ..models.tables import Material

    db = SessionLocal()
    try:
        if db.query(Material).count() == 0:
            from .seed import seed
            seed(force=False)
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
