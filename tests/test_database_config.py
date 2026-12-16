
import pytest

from app.db.config import build_database_url


def test_database_url_uses_configured_environment(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DB_PASSWORD", "test-secret")
    monkeypatch.setenv("AGENTOPS_DB_USER", "test_user")
    monkeypatch.setenv("AGENTOPS_DB_HOST", "localhost")
    monkeypatch.setenv("AGENTOPS_DB_PORT", "5433")
    monkeypatch.setenv("AGENTOPS_DB_NAME", "test_db")

    url = build_database_url()

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "test_user"
    assert url.password == "test-secret"
    assert url.host == "localhost"
    assert url.port == 5433
    assert url.database == "test_db"


def test_database_password_is_required(monkeypatch):
    monkeypatch.delenv("AGENTOPS_DB_PASSWORD", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(
        RuntimeError,
        match="AGENTOPS_DB_PASSWORD",
    ):
        build_database_url()
