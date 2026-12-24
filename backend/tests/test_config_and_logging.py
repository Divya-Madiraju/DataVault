"""Unit tests for configuration validation and structured logging."""

import json
import logging

import pytest

from app.core.config import Settings, validate_production_settings
from app.core.logging import JsonLogFormatter, redact_sensitive, request_id_ctx


@pytest.mark.unit
def test_cors_origin_list_parses_csv() -> None:
    s = Settings(cors_origins="http://a.test, https://b.test , ")
    assert s.cors_origin_list == ["http://a.test", "https://b.test"]


@pytest.mark.unit
def test_production_settings_rejects_default_secret() -> None:
    s = Settings(
        app_env="production",
        secret_key="dev-only-insecure-secret-key-change-in-production-32bytes",
        encryption_key="k" * 32,
    )
    with pytest.raises(ValueError, match="SECRET_KEY"):
        validate_production_settings(s)


@pytest.mark.unit
def test_production_settings_requires_encryption_key() -> None:
    s = Settings(app_env="production", secret_key="x" * 40, encryption_key=None)
    with pytest.raises(ValueError, match="ENCRYPTION_KEY"):
        validate_production_settings(s)


@pytest.mark.unit
def test_redact_sensitive_fields_recursively() -> None:
    data = {
        "username": "alice",
        "password": "secret-value",
        "nested": {"access_token": "tok", "dataset_name": "sales"},
        "items": [{"api_key": "123", "rows": 10}],
    }
    redacted = redact_sensitive(data)
    assert redacted["username"] == "alice"
    assert redacted["password"] == "[REDACTED]"
    assert redacted["nested"]["access_token"] == "[REDACTED]"
    assert redacted["nested"]["dataset_name"] == "sales"
    assert redacted["items"][0]["api_key"] == "[REDACTED]"
    assert redacted["items"][0]["rows"] == 10


@pytest.mark.unit
def test_json_log_formatter_includes_request_id() -> None:
    token = request_id_ctx.set("req-abc-123")
    try:
        record = logging.LogRecord(
            name="datavault.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello world",
            args=(),
            exc_info=None,
        )
        record.extra_fields = {"token": "should-hide", "action": "login"}
        parsed = json.loads(JsonLogFormatter().format(record))
        assert parsed["request_id"] == "req-abc-123"
        assert parsed["message"] == "hello world"
        assert parsed["token"] == "[REDACTED]"
        assert parsed["action"] == "login"
    finally:
        request_id_ctx.reset(token)
