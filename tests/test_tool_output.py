
import pytest

from app.tools.executor import (
    ToolOutputValidationError,
    validate_tool_output,
)


def test_valid_json_output_is_preserved():
    output = {
        "service": "payments-api",
        "healthy": True,
        "replicas": 3,
        "metadata": None,
    }

    result = validate_tool_output(output)

    assert result == output


def test_output_is_normalized_into_independent_copy():
    output = {
        "deployment": {
            "service": "payments-api",
        }
    }

    result = validate_tool_output(output)

    assert result == output
    assert result is not output
    assert result["deployment"] is not output["deployment"]


def test_non_serializable_object_is_rejected():
    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            {"connection": object()}
        )


def test_non_string_dictionary_key_is_rejected():
    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            {123: "invalid-key"}
        )


def test_non_finite_float_is_rejected():
    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            {"latency": float("nan")}
        )


def test_positive_infinity_is_rejected():
    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            {"latency": float("inf")}
        )


def test_negative_infinity_is_rejected():
    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            {"latency": float("-inf")}
        )


def test_oversized_output_is_rejected():
    output = {
        "payload": "x" * 1000,
    }

    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            output,
            max_bytes=100,
        )


def test_excessive_nesting_is_rejected():
    output = {
        "level": {
            "level": {
                "level": "deep",
            }
        }
    }

    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            output,
            max_depth=2,
        )


def test_circular_reference_is_rejected():
    output = {}
    output["self"] = output

    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(output)


def test_repeated_non_circular_reference_is_allowed():
    shared = {
        "service": "payments-api",
    }

    output = {
        "primary": shared,
        "secondary": shared,
    }

    result = validate_tool_output(output)

    assert result["primary"] == result["secondary"]


def test_invalid_max_bytes_is_rejected():
    with pytest.raises(ValueError):
        validate_tool_output(
            {"status": "healthy"},
            max_bytes=0,
        )


def test_invalid_max_depth_is_rejected():
    with pytest.raises(ValueError):
        validate_tool_output(
            {"status": "healthy"},
            max_depth=-1,
        )


def test_utf8_output_size_is_enforced():
    output = {
        "message": "健康",
    }

    with pytest.raises(ToolOutputValidationError):
        validate_tool_output(
            output,
            max_bytes=10,
        )
