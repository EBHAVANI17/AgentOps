
import os
import secrets
from pathlib import Path

import psycopg
from psycopg import sql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"

load_dotenv(ENV_FILE)

admin_user = os.getenv("AGENTOPS_DB_USER", "agentops_app")
admin_password = os.getenv("AGENTOPS_DB_PASSWORD")

if not admin_password:
    raise RuntimeError("AGENTOPS_DB_PASSWORD is not configured.")

host = os.getenv("AGENTOPS_DB_HOST", "127.0.0.1")
port = int(os.getenv("AGENTOPS_DB_PORT", "5433"))
database = os.getenv("AGENTOPS_DB_NAME", "agentops")

# Generate independent credentials. Never print them.
migrator_password = secrets.token_urlsafe(32)
runtime_password = secrets.token_urlsafe(32)

def update_env_file() -> None:
    existing = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""

    managed_keys = {
        "AGENTOPS_DB_MIGRATOR_USER",
        "AGENTOPS_DB_MIGRATOR_PASSWORD",
        "AGENTOPS_DB_RUNTIME_USER",
        "AGENTOPS_DB_RUNTIME_PASSWORD",
    }

    lines = [
        line
        for line in existing.splitlines()
        if not any(
            line.strip().startswith(key + "=")
            for key in managed_keys
        )
    ]

    lines.extend([
        "AGENTOPS_DB_MIGRATOR_USER=agentops_migrator",
        f"AGENTOPS_DB_MIGRATOR_PASSWORD={migrator_password}",
        "AGENTOPS_DB_RUNTIME_USER=agentops_runtime",
        f"AGENTOPS_DB_RUNTIME_PASSWORD={runtime_password}",
    ])

    ENV_FILE.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

def create_login_role(
    cursor,
    role_name: str,
    password: str,
) -> None:
    statement = sql.SQL(
        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
        "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
    ).format(
        sql.Identifier(role_name),
        sql.Literal(password),
    )
    cursor.execute(statement)

def main() -> None:
    update_env_file()

    try:
        with psycopg.connect(
            host=host,
            port=port,
            dbname=database,
            user=admin_user,
            password=admin_password,
            autocommit=True,
        ) as connection:

            with connection.cursor() as cursor:

                # Non-login owner role.
                cursor.execute("""
                    CREATE ROLE agentops_db_owner
                    NOLOGIN NOSUPERUSER NOCREATEDB
                    NOCREATEROLE NOREPLICATION NOBYPASSRLS
                """)

                # Dedicated login identities.
                create_login_role(
                    cursor,
                    "agentops_migrator",
                    migrator_password,
                )

                create_login_role(
                    cursor,
                    "agentops_runtime",
                    runtime_password,
                )

                # Migration login may explicitly assume the owner role.
                cursor.execute("""
                    GRANT agentops_db_owner TO agentops_migrator
                """)

                # Transfer ownership away from the bootstrap superuser.
                cursor.execute("""
                    ALTER DATABASE agentops OWNER TO agentops_db_owner
                """)

                cursor.execute("""
                    ALTER SCHEMA public OWNER TO agentops_db_owner
                """)

                # Restrict public schema creation.
                cursor.execute("""
                    REVOKE CREATE ON SCHEMA public FROM PUBLIC
                """)

                # Database connection permissions.
                cursor.execute("""
                    GRANT CONNECT ON DATABASE agentops
                    TO agentops_migrator, agentops_runtime
                """)

                # Runtime can access the schema but cannot create objects.
                cursor.execute("""
                    GRANT USAGE ON SCHEMA public TO agentops_runtime
                """)

        print("Database roles created successfully.")
        print("Database ownership transferred to agentops_db_owner.")
        print("Migration and runtime credentials saved in .env.")
        print("Credentials were not printed.")

    except Exception:
        print(
            "Role bootstrap failed. Check database state before retrying."
        )
        raise

if __name__ == "__main__":
    main()