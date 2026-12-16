
from alembic import context
from sqlalchemy import create_engine

from app.db import Base, AuditEventRecord
from app.db.config import build_migration_database_url


config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=build_migration_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(
        build_migration_database_url(),
        pool_pre_ping=True,
        echo=False,
    )

    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            # Alembic starts and owns the transaction.
            with context.begin_transaction():
                # Ensure custom roles exist on managed Postgres (e.g. Neon) before assuming ownership.
                connection.exec_driver_sql(
                    "DO $$ BEGIN "
                    "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_runtime') THEN "
                    "CREATE ROLE agentops_runtime NOLOGIN; "
                    "END IF; "
                    "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN "
                    "CREATE ROLE agentops_db_owner NOLOGIN; "
                    "EXECUTE 'GRANT agentops_db_owner TO ' || quote_ident(current_user); "
                    "END IF; "
                    "GRANT ALL ON SCHEMA public TO agentops_db_owner; "
                    "GRANT USAGE ON SCHEMA public TO agentops_runtime; "
                    "END $$;"
                )
                # Assume object ownership inside that transaction.
                connection.exec_driver_sql(
                    "SET LOCAL ROLE agentops_db_owner"
                )

                context.run_migrations()

    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
