"""Prometheus metrics registry, bounded HTTP instrumentation, and text exporter."""

import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import BaseHTTPMiddleware

METRICS_REGISTRY = CollectorRegistry()

HTTP_REQUESTS_TOTAL = Counter(
    "datavault_http_requests_total",
    "Total HTTP requests handled by DataVault API.",
    labelnames=["method", "path", "status"],
    registry=METRICS_REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "datavault_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    labelnames=["method", "path"],
    registry=METRICS_REGISTRY,
)


def record_http_metric(method: str, path_label: str, status_code: int, duration_s: float) -> None:
    """Record bounded-cardinality HTTP request count and duration."""
    HTTP_REQUESTS_TOTAL.labels(
        method=method.upper(),
        path=path_label,
        status=str(status_code),
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method.upper(),
        path=path_label,
    ).observe(max(0.0, duration_s))


def export_metrics() -> tuple[bytes, str]:
    """Serialize active Prometheus registry to exposition bytes and media type."""
    return generate_latest(METRICS_REGISTRY), CONTENT_TYPE_LATEST


class RequestMetricsMiddleware(BaseHTTPMiddleware):
    """Collect request count and latency using matched route templates."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)
        t0 = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path_label = str(getattr(route, "path", None) or "unmatched")
        record_http_metric(
            request.method, path_label, response.status_code, time.perf_counter() - t0
        )
        return response
