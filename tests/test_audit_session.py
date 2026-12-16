
import pytest
from unittest.mock import MagicMock

from app.db.session import (
    clear_tenant_context,
    set_tenant_context,
    tenant_session,
    validate_tenant_id,
)


def test_validate_tenant_id_valid():
    assert validate_tenant_id("tenant-123") == "tenant-123"
    assert validate_tenant_id("tenant_enterprise_456") == "tenant_enterprise_456"
    assert validate_tenant_id("a") == "a"
    assert validate_tenant_id("x" * 128) == "x" * 128


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "   ",
        " tenant",
        "tenant ",
        "x" * 129,
    ],
)
def test_validate_tenant_id_invalid_values(invalid_id):
    with pytest.raises(ValueError):
        validate_tenant_id(invalid_id)


@pytest.mark.parametrize("non_string", [None, 123, [], {}, True])
def test_validate_tenant_id_type_error(non_string):
    with pytest.raises(TypeError):
        validate_tenant_id(non_string)


def test_set_tenant_context_executes_parameterized_query():
    mock_session = MagicMock()
    set_tenant_context(mock_session, "tenant-abc")

    mock_session.execute.assert_called_once()
    call_args = mock_session.execute.call_args
    sql_text = str(call_args[0][0])
    params = call_args[0][1]

    assert "set_config" in sql_text
    assert "app.tenant_id" in sql_text
    assert params == {"tenant_id": "tenant-abc"}


def test_clear_tenant_context_executes():
    mock_session = MagicMock()
    clear_tenant_context(mock_session)

    mock_session.execute.assert_called_once()
    call_args = mock_session.execute.call_args
    sql_text = str(call_args[0][0])
    assert "set_config" in sql_text
    assert "app.tenant_id" in sql_text


def test_tenant_session_lifecycle_success():
    mock_session = MagicMock()
    mock_session_factory = MagicMock(return_value=mock_session)
    mock_begin = MagicMock()
    mock_session.begin.return_value.__enter__ = MagicMock(return_value=mock_begin)
    mock_session.begin.return_value.__exit__ = MagicMock(return_value=None)

    with tenant_session("tenant-xyz", session_factory=mock_session_factory) as s:
        assert s is mock_session
        mock_session.execute.assert_called_once()

    # Session closed on normal exit
    mock_session.close.assert_called_once()


def test_tenant_session_lifecycle_on_exception():
    mock_session = MagicMock()
    mock_session_factory = MagicMock(return_value=mock_session)
    mock_session.begin.return_value.__enter__ = MagicMock()
    mock_session.begin.return_value.__exit__ = MagicMock(return_value=None)

    with pytest.raises(RuntimeError, match="Test failure inside session"):
        with tenant_session("tenant-xyz", session_factory=mock_session_factory):
            raise RuntimeError("Test failure inside session")

    # Session must still be closed even when exception occurs
    mock_session.close.assert_called_once()
