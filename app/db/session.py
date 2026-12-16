
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.config import create_migrator_engine, create_runtime_engine


def validate_tenant_id(tenant_id: str) -> str:
    """
    Validate that tenant_id is safe and meets requirements.

    Must be a non-empty string between 1 and 128 characters with no leading/trailing whitespace.
    """
    if not isinstance(tenant_id, str):
        raise TypeError("tenant_id must be a string.")

    cleaned = tenant_id.strip()
    if not cleaned or len(cleaned) > 128:
        raise ValueError(
            "tenant_id must be a non-empty string between 1 and 128 characters."
        )

    if cleaned != tenant_id:
        raise ValueError("tenant_id must not have leading or trailing whitespace.")

    return cleaned


def set_tenant_context(session: Session, tenant_id: str) -> None:
    """
    Set transaction-local tenant context for PostgreSQL Row-Level Security.

    Sets both 'app.tenant_id' and 'agentops.authenticated_tenant' (SQL Rev 1.10 dual-GUC).
    The third parameter 'true' ensures the configuration is local to the current
    transaction and automatically resets when the transaction commits or rolls back.
    """
    valid_id = validate_tenant_id(tenant_id)
    session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true), set_config('agentops.authenticated_tenant', :tenant_id, true)"),
        {"tenant_id": valid_id},
    )


def clear_tenant_context(session: Session) -> None:
    """
    Clear transaction-local tenant context for both GUCs.
    """
    session.execute(
        text("SELECT set_config('app.tenant_id', '', true), set_config('agentops.authenticated_tenant', '', true)")
    )


def create_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """
    Create a SQLAlchemy sessionmaker bound to the given engine or the default runtime engine.
    """
    target_engine = engine if engine is not None else create_runtime_engine()
    return sessionmaker(
        bind=target_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


# Default global session factory for the application runtime
_default_session_factory: sessionmaker[Session] | None = None


def get_default_session_factory() -> sessionmaker[Session]:
    global _default_session_factory
    if _default_session_factory is None:
        _default_session_factory = create_session_factory()
    return _default_session_factory


@contextmanager
def tenant_session(
    tenant_id: str,
    session_factory: sessionmaker[Session] | None = None,
) -> Iterator[Session]:
    """
    Context manager providing a transaction-managed SQLAlchemy session scoped
    to a specific tenant using PostgreSQL Row-Level Security.

    The session sets app.tenant_id as a transaction-local setting upon transaction start.
    If an exception occurs within the block, the transaction is rolled back.
    When exiting normally, the transaction is committed.
    The session is always closed upon exit, releasing the connection to the pool.
    """
    factory = session_factory if session_factory is not None else get_default_session_factory()
    session = factory()
    try:
        with session.begin():
            set_tenant_context(session, tenant_id)
            yield session
    finally:
        session.close()


def create_admin_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """
    Create a session factory bound to the migrator engine for trusted administrative tasks.
    """
    target_engine = engine if engine is not None else create_migrator_engine()
    return sessionmaker(
        bind=target_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


_OWNER_ROLE_SQL = (
    "DO $$ BEGIN "
    "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN "
    "EXECUTE 'SET LOCAL ROLE agentops_db_owner'; "
    "END IF; END $$;"
)


def set_owner_role(conn: Any) -> None:
    """Switch to agentops_db_owner when present (no-op on Neon/managed Postgres)."""
    conn.execute(text(_OWNER_ROLE_SQL))


@contextmanager
def admin_session(
    session_factory: sessionmaker[Session] | None = None,
) -> Iterator[Session]:
    """
    Context manager providing an administrative database session.
    Assumes the agentops_db_owner role (when present) to perform trusted provisioning.
    """
    factory = session_factory if session_factory is not None else create_admin_session_factory()
    session = factory()
    try:
        with session.begin():
            set_owner_role(session)
            yield session
    finally:
        session.close()
