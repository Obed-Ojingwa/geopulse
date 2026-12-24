"""SQLAlchemy engine and session."""

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

engine = create_engine(
    get_settings().sqlalchemy_url,
    pool_size=5,
    max_overflow=5,
    pool_pre_ping=True,  # Supabase drops idle connections; test before use
    # None disables prepared statements, which the transaction-mode pooler cannot handle.
    connect_args={"prepare_threshold": None, "connect_timeout": 10},
)


@event.listens_for(engine, "connect")
def set_search_path(connection, _record):
    """Supabase installs PostGIS in the `extensions` schema, local Postgres in `public`."""
    connection.execute("SET search_path TO public, extensions")
    connection.commit()


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
