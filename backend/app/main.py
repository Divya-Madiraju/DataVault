"""DataVault FastAPI application factory and core health endpoints."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_v1_router
from app.core.cache import get_cache
from app.core.config import Settings, get_settings, validate_production_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.metrics import RequestMetricsMiddleware, export_metrics
from app.db.session import check_db_health
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware

logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    validate_production_settings(settings)
    logger.info(
        "Starting DataVault API",
        extra={"extra_fields": {"env": settings.app_env, "version": __version__}},
    )
    yield
    logger.info("Shutting down DataVault API")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(level=cfg.log_level, log_format=cfg.log_format)

    app = FastAPI(
        title=f"{cfg.app_name} API",
        description=(
            "Enterprise Data Management, Governance & Analytics Platform API. "
            "All dataset operations enforce authentication, RBAC, and tenant isolation."
        ),
        version=__version__,
        docs_url="/docs" if not cfg.is_production else None,
        redoc_url="/redoc" if not cfg.is_production else None,
        openapi_url="/openapi.json" if not cfg.is_production else None,
        lifespan=_lifespan,
    )
    app.state.settings = cfg

    # Middleware (last added executes first)
    app.add_middleware(RequestMetricsMiddleware)
    app.add_middleware(RateLimitMiddleware, settings=cfg)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Organization-ID"],
    )

    register_exception_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, Any]:
        """Liveness probe returning basic service status."""
        return {
            "status": "ok",
            "service": cfg.app_name,
            "version": __version__,
            "environment": cfg.app_env,
        }

    @app.get("/ready", tags=["health"])
    def ready(response: Response) -> dict[str, Any]:
        """Readiness probe verifying database and cache connectivity."""
        db_ok = check_db_health()
        redis_ok = get_cache(cfg).ping()
        overall = "ready" if db_ok else "degraded"
        if not db_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": overall,
            "checks": {
                "database": "ok" if db_ok else "unavailable",
                "redis": "ok" if redis_ok else "unavailable",
            },
        }

    @app.get("/metrics", tags=["health"])
    def metrics() -> Response:
        """Expose Prometheus-formatted API request count and latency histograms."""
        payload, media_type = export_metrics()
        return Response(content=payload, media_type=media_type)

    app.include_router(api_v1_router, prefix=cfg.api_v1_prefix)
    return app


app = create_app()
