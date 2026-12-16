
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.engine import Engine


load_dotenv()


def _normalize_db_url(raw: str) -> URL:
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return make_url(raw)


def build_database_url() -> URL:
    """
    Construct the PostgreSQL connection URL from environment variables.

    Supports DATABASE_URL (e.g., Neon/Supabase) or discrete AGENTOPS_DB_* vars.
    Credentials are never hardcoded into application source.
    """
    password = os.getenv("AGENTOPS_DB_PASSWORD")
    direct = os.getenv("DATABASE_URL", "").strip()
    if direct and not (password and os.getenv("AGENTOPS_DB_HOST", "").strip()):
        return _normalize_db_url(direct)

    if not password:
        raise RuntimeError(
            "AGENTOPS_DB_PASSWORD is not configured."
        )

    query = {}
    sslmode = os.getenv("AGENTOPS_DB_SSLMODE", "").strip()
    if sslmode:
        query["sslmode"] = sslmode

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("AGENTOPS_DB_USER", "agentops_app"),
        password=password,
        host=os.getenv("AGENTOPS_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("AGENTOPS_DB_PORT", "5433")),
        database=os.getenv("AGENTOPS_DB_NAME", "agentops"),
        query=query,
    )


def create_database_engine() -> Engine:
    """
    Create the synchronous SQLAlchemy engine.

    pool_pre_ping detects stale connections before checkout.
    """

    return create_engine(
        build_database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,
        echo=False,
    )

def build_migration_database_url() -> URL:
    """Build a connection URL for the dedicated Alembic identity (prefers unpooled Neon URL)."""
    unpooled = os.getenv("DATABASE_URL_UNPOOLED", "").strip()
    direct = os.getenv("DATABASE_URL", "").strip()
    if not os.getenv("AGENTOPS_DB_HOST", "").strip():
        if unpooled:
            return _normalize_db_url(unpooled)
        if direct:
            return _normalize_db_url(direct)

    username = os.getenv("AGENTOPS_DB_MIGRATOR_USER")
    password = os.getenv("AGENTOPS_DB_MIGRATOR_PASSWORD")

    if username and password:
        return URL.create(
            drivername="postgresql+psycopg",
            username=username,
            password=password,
            host=os.getenv("AGENTOPS_DB_HOST", "127.0.0.1"),
            port=int(os.getenv("AGENTOPS_DB_PORT", "5433")),
            database=os.getenv("AGENTOPS_DB_NAME", "agentops"),
        )

    if unpooled:
        return _normalize_db_url(unpooled)
    if direct:
        return _normalize_db_url(direct)

    raise RuntimeError(
        "Migration database credentials are not configured."
    )

def build_runtime_database_url() -> URL | str:
    direct = os.getenv("DATABASE_URL", "").strip()
    if direct and not os.getenv("AGENTOPS_DB_HOST", "").strip():
        return _normalize_db_url(direct)

    username = os.getenv("AGENTOPS_DB_RUNTIME_USER", "agentops_runtime")
    password = os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD")

    if password:
        return URL.create(
            drivername="postgresql+psycopg",
            username=username,
            password=password,
            host=os.getenv("AGENTOPS_DB_HOST", "127.0.0.1"),
            port=int(os.getenv("AGENTOPS_DB_PORT", "5433")),
            database=os.getenv("AGENTOPS_DB_NAME", "agentops"),
        )

    if direct:
        return _normalize_db_url(direct)

    raise RuntimeError("Runtime database credentials are not configured.")


def create_runtime_engine() -> Engine:
    """
    Create the synchronous SQLAlchemy engine for runtime operations,
    using the restricted agentops_runtime role.
    """
    return create_engine(
        build_runtime_database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,
        echo=False,
    )


def create_migrator_engine() -> Engine:
    """
    Create the synchronous SQLAlchemy engine for administrative/migration operations,
    using the agentops_migrator role.
    """
    return create_engine(
        build_migration_database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,
        echo=False,
    )
