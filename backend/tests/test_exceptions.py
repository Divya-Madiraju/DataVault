"""Unit tests for exception handlers and common API schemas."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.exceptions import (
    AuthorizationError,
    NotFoundError,
    register_exception_handlers,
)
from app.middleware.request_id import RequestIDMiddleware
from app.schemas.common import PaginatedResponse


class _SamplePayload(BaseModel):
    count: int


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    register_exception_handlers(app)

    @app.get("/not-found")
    def _nf() -> dict[str, str]:
        raise NotFoundError("Dataset missing")

    @app.get("/forbidden")
    def _fb() -> dict[str, str]:
        raise AuthorizationError("Access denied")

    @app.get("/boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError("sensitive internal detail")

    @app.post("/validate")
    def _val(body: _SamplePayload) -> dict[str, int]:
        return {"count": body.count}

    return app


@pytest.mark.unit
def test_domain_exceptions_return_structured_envelope() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    resp = client.get("/not-found", headers={"X-Request-ID": "trace-1"})
    assert resp.status_code == 404
    assert resp.headers["X-Request-ID"] == "trace-1"
    body = resp.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Dataset missing"
    assert body["error"]["request_id"] == "trace-1"

    resp_fb = client.get("/forbidden")
    assert resp_fb.status_code == 403
    assert resp_fb.json()["error"]["code"] == "forbidden"


@pytest.mark.unit
def test_unexpected_exception_hides_internal_details() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    resp = client.get("/boom")
    assert resp.status_code == 500
    assert "sensitive internal detail" not in resp.text
    assert resp.json()["error"]["code"] == "internal_error"


@pytest.mark.unit
def test_validation_error_returns_sanitized_422() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    resp = client.post("/validate", json={"count": "not-an-int"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    assert isinstance(resp.json()["error"]["details"], list)


@pytest.mark.unit
def test_paginated_response_pages_calculation() -> None:
    page = PaginatedResponse.create(items=[1, 2, 3], total=21, page=1, page_size=10)
    assert page.pages == 3
    empty = PaginatedResponse.create(items=[], total=0, page=1, page_size=10)
    assert empty.pages == 0
