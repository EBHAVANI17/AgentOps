"""
Unit Tests for Phase 3.0 Pydantic Schemas and RFC 7807 Exception Handlers.

Validates:
1. Pydantic v2 transport models (ToolDefinition, ToolInvocationRequest,
   ToolInvocationResponse, TaskSubmissionRequest, TaskStatusResponse).
2. Boundary constraints, regex validation, immutability, and serialization.
3. RFC 7807 Problem Details formatting on HTTP errors (401, 404, 422, 500).
4. Header preservation (including WWW-Authenticate: Bearer on 401).
5. Information-leakage prevention (zero tracebacks, secrets, or raw inputs in errors).
6. Backward compatibility with existing public /health route.
"""

from datetime import datetime, timezone
import json
import os
import sys
from uuid import UUID, uuid4

# Ensure agentops-platform repository root is in sys.path
repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from fastapi import FastAPI, status
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
import pytest
from starlette.datastructures import Headers
from starlette.requests import Request

from app.main import (
    app,
    http_exception_handler,
    request_validation_exception_handler,
    unhandled_exception_handler,
)
from app.tools.schemas import (
    TaskStatusResponse,
    TaskSubmissionRequest,
    ToolDefinition,
    ToolInvocationRequest,
    ToolInvocationResponse,
    ToolRiskLevel,
)


# =============================================================================
# 1. Tests for app.tools.schemas Pydantic Models
# =============================================================================

class TestToolDefinitionSchema:
    def test_valid_tool_definition(self):
        tool = ToolDefinition(
            name="kubernetes_rollback",
            version="1.2.0",
            description="Rolls back deployment to specified revision.",
            risk_level=ToolRiskLevel.HIGH,
            requires_approval=True,
            parameter_schema={
                "type": "object",
                "properties": {
                    "deployment": {"type": "string"},
                    "revision": {"type": "integer"},
                },
                "required": ["deployment", "revision"],
            },
        )
        assert tool.name == "kubernetes_rollback"
        assert tool.version == "1.2.0"
        assert tool.risk_level == ToolRiskLevel.HIGH
        assert tool.requires_approval is True
        assert "deployment" in tool.parameter_schema["properties"]

    def test_tool_definition_serialization(self):
        tool = ToolDefinition(
            name="search_logs",
            version="0.1.0",
            description="Searches audit logs.",
        )
        data = tool.model_dump()
        assert data["name"] == "search_logs"
        assert data["risk_level"] == "LOW"
        assert data["requires_approval"] is False

        json_str = tool.model_dump_json()
        assert '"name":"search_logs"' in json_str

        # Round-trip validation
        reloaded = ToolDefinition.model_validate_json(json_str)
        assert reloaded == tool

    def test_tool_definition_invalid_version_pattern(self):
        with pytest.raises(ValidationError) as exc_info:
            ToolDefinition(
                name="invalid_tool",
                version="1.0",  # Missing patch version
                description="Invalid semver",
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("version",) for e in errors)

    def test_tool_definition_invalid_name_characters(self):
        with pytest.raises(ValidationError) as exc_info:
            ToolDefinition(
                name="tool with spaces!",
                version="1.0.0",
                description="Invalid name characters",
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("name",) for e in errors)

    def test_tool_definition_immutability(self):
        tool = ToolDefinition(
            name="immutable_tool",
            version="1.0.0",
            description="Testing immutability",
        )
        with pytest.raises(ValidationError):
            tool.name = "mutated_name"  # frozen=True

    def test_tool_definition_extra_fields_forbidden(self):
        with pytest.raises(ValidationError):
            ToolDefinition(
                name="test_tool",
                version="1.0.0",
                description="Extra forbidden",
                unauthorized_extra_field="malicious_payload",
            )


class TestToolInvocationSchemas:
    def test_valid_invocation_request(self):
        exec_id = uuid4()
        req = ToolInvocationRequest(
            execution_id=exec_id,
            tool_name="database_query",
            arguments={"query": "SELECT 1;", "limit": 10},
        )
        assert req.execution_id == exec_id
        assert req.tool_name == "database_query"
        assert req.arguments["limit"] == 10

    def test_invocation_request_invalid_execution_id(self):
        with pytest.raises(ValidationError):
            ToolInvocationRequest(
                execution_id="not-a-valid-uuid",
                tool_name="test_tool",
            )

    def test_valid_invocation_response_success(self):
        exec_id = uuid4()
        res = ToolInvocationResponse(
            execution_id=exec_id,
            tool_name="weather_lookup",
            status="SUCCESS",
            output={"temperature": 72, "unit": "F"},
            duration_ms=45,
        )
        assert res.status == "SUCCESS"
        assert res.output["temperature"] == 72
        assert res.duration_ms == 45
        assert res.error is None

    def test_valid_invocation_response_failure(self):
        exec_id = uuid4()
        res = ToolInvocationResponse(
            execution_id=exec_id,
            tool_name="weather_lookup",
            status="FAILED",
            error="API rate limit exceeded",
            duration_ms=120,
        )
        assert res.status == "FAILED"
        assert res.error == "API rate limit exceeded"
        assert res.output is None

    def test_invocation_response_invalid_status_value(self):
        with pytest.raises(ValidationError):
            ToolInvocationResponse(
                execution_id=uuid4(),
                tool_name="test_tool",
                status="UNKNOWN_STATUS",  # Must match SUCCESS|FAILED|DENIED
                duration_ms=10,
            )

    def test_invocation_response_negative_duration_forbidden(self):
        with pytest.raises(ValidationError):
            ToolInvocationResponse(
                execution_id=uuid4(),
                tool_name="test_tool",
                status="SUCCESS",
                duration_ms=-1,  # ge=0
            )


class TestTaskEnvelopes:
    def test_valid_task_submission_request(self):
        req = TaskSubmissionRequest(
            prompt="Analyze the incident alerts and suggest remediation steps.",
            agent_id="agent-sre-01",
            parameters={"max_turns": 10, "dry_run": True},
        )
        assert req.agent_id == "agent-sre-01"
        assert req.parameters["dry_run"] is True

    def test_task_submission_empty_prompt_forbidden(self):
        with pytest.raises(ValidationError):
            TaskSubmissionRequest(
                prompt="",  # min_length=1
                agent_id="agent-01",
            )

    def test_valid_task_status_response(self):
        task_id = uuid4()
        now = datetime.now(timezone.utc)
        res = TaskStatusResponse(
            task_id=task_id,
            status="COMPLETED",
            result={"remediation": "Rollback successful"},
            created_at=now,
            updated_at=now,
        )
        assert res.task_id == task_id
        assert res.status == "COMPLETED"
        assert res.result["remediation"] == "Rollback successful"

    def test_task_status_invalid_status(self):
        with pytest.raises(ValidationError):
            TaskStatusResponse(
                task_id=uuid4(),
                status="CANCELLED",  # Must match SUBMITTED|PENDING|EXECUTING|COMPLETED|FAILED
            )


# =============================================================================
# 2. Tests for RFC 7807 Exception Handlers and HTTP Statuses
# =============================================================================

@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


class TestRFC7807Handlers:
    def test_health_endpoint_remains_unchanged(self, client):
        """Verifies zero regression on the existing public /health endpoint."""
        response = client.get("/health")
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"status": "ok", "service": "agentops-runtime"}
        assert "application/json" in response.headers["content-type"]

    def test_auth_me_unauthenticated_returns_rfc7807_and_www_authenticate(self, client):
        """
        Verifies 401 Unauthorized returns RFC 7807 Problem Details and preserves
        the WWW-Authenticate: Bearer challenge header.
        """
        response = client.get("/api/v1/auth/me")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["content-type"] == "application/problem+json"
        assert response.headers["www-authenticate"] == "Bearer"

        data = response.json()
        assert data["type"] == "about:blank"
        assert data["title"] == "Unauthorized"
        assert data["status"] == 401
        assert "Bearer" in data["detail"]
        assert data["instance"] == "/api/v1/auth/me"

    def test_auth_me_invalid_scheme_returns_rfc7807_401(self, client):
        """Verifies invalid auth scheme returns 401 problem details with WWW-Authenticate."""
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["content-type"] == "application/problem+json"
        assert response.headers["www-authenticate"] == "Bearer"

        data = response.json()
        assert data["status"] == 401
        assert "Bearer scheme is required" in data["detail"]

    def test_nonexistent_route_returns_rfc7807_404(self, client):
        """Verifies 404 Not Found returns RFC 7807 problem details."""
        response = client.get("/api/v1/non-existent-endpoint")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.headers["content-type"] == "application/problem+json"

        data = response.json()
        assert data["type"] == "about:blank"
        assert data["title"] == "Not Found"
        assert data["status"] == 404
        assert data["instance"] == "/api/v1/non-existent-endpoint"

    @pytest.mark.anyio
    async def test_validation_error_handler_sanitizes_input(self):
        """
        Directly tests request_validation_exception_handler to verify that submitted
        sensitive values (e.g. passwords, tokens) are NEVER included in RFC 7807 errors.
        """
        # Define a model with a secret field
        class SecretPayload(BaseModel):
            username: str
            secret_token: int  # Requires int, submit string to trigger validation error

        try:
            SecretPayload(username="admin", secret_token="sensitive-raw-secret-12345")
        except ValidationError as val_err:
            raw_val_error = RequestValidationError(val_err.errors())

        # Construct a synthetic mock Request
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/test-validation",
            "headers": [],
        }
        mock_request = Request(scope)

        response = await request_validation_exception_handler(mock_request, raw_val_error)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.headers["content-type"] == "application/problem+json"

        data = json.loads(response.body.decode("utf-8"))
        assert data["type"] == "https://agentops.dev/errors/validation-error"
        assert data["title"] == "Unprocessable Entity"
        assert data["status"] == 422
        assert data["instance"] == "/api/v1/test-validation"

        # Anti-leakage verification:
        response_text = response.body.decode("utf-8")
        assert "sensitive-raw-secret-12345" not in response_text
        assert "input" not in data["errors"][0]
        assert data["errors"][0]["field"] == "secret_token"
        assert "message" in data["errors"][0]
        assert "type" in data["errors"][0]

    def test_end_to_end_validation_error_via_testclient(self):
        """
        Verifies end-to-end FastAPI RequestValidationError interception using
        TestClient with a route accepting a Pydantic transport model.
        """
        # Dynamically register an ephemeral test route on app
        @app.post("/api/v1/test/validate-tool")
        def validate_tool_endpoint(tool: ToolDefinition):
            return {"status": "ok", "name": tool.name}

        c = TestClient(app, raise_server_exceptions=False)
        # Post invalid payload: invalid version pattern and unauthorized extra field
        response = c.post(
            "/api/v1/test/validate-tool",
            json={
                "name": "valid_tool",
                "version": "bad-version",  # Fails regex
                "description": "testing",
                "secret_key": "top-secret-password-123",  # Extra forbidden
            },
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.headers["content-type"] == "application/problem+json"

        data = response.json()
        assert data["type"] == "https://agentops.dev/errors/validation-error"
        assert data["title"] == "Unprocessable Entity"
        assert data["status"] == 422
        assert data["instance"] == "/api/v1/test/validate-tool"

        # Anti-leakage verification:
        raw_response_text = response.text
        assert "top-secret-password-123" not in raw_response_text
        for err in data["errors"]:
            assert "input" not in err
            assert "field" in err
            assert "message" in err

    @pytest.mark.anyio
    async def test_unhandled_exception_handler_zero_leakage(self):
        """
        Directly tests unhandled_exception_handler to verify that tracebacks,
        internal error strings, and database connection secrets are NEVER leaked.
        """
        sensitive_internal_exception = RuntimeError(
            "FATAL: Database connection postgresql://admin:SuperSecretPass123@db.internal:5432 failed!"
        )

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/internal-crash",
            "headers": [],
        }
        mock_request = Request(scope)

        response = await unhandled_exception_handler(mock_request, sensitive_internal_exception)
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert response.headers["content-type"] == "application/problem+json"

        data = json.loads(response.body.decode("utf-8"))
        assert data["type"] == "https://agentops.dev/errors/internal-server-error"
        assert data["title"] == "Internal Server Error"
        assert data["status"] == 500
        assert data["detail"] == "An unexpected internal server error occurred."
        assert data["instance"] == "/api/v1/internal-crash"

        # Anti-leakage verification:
        response_text = response.body.decode("utf-8")
        assert "SuperSecretPass123" not in response_text
        assert "db.internal" not in response_text
        assert "FATAL" not in response_text
        assert "Traceback" not in response_text
