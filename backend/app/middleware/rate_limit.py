"""Redis-backed fixed-window rate limiting middleware with safe fallback."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.cache import get_cache
from app.core.config import Settings
from app.core.logging import request_id_ctx


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limits per-client request rate, with stricter limits on auth routes."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        if self.settings.app_env == "test" or path in ("/health", "/ready", "/metrics"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        is_auth_route = path.startswith(f"{self.settings.api_v1_prefix}/auth")
        limit = (
            self.settings.auth_rate_limit_per_minute
            if is_auth_route
            else self.settings.rate_limit_requests_per_minute
        )
        bucket = "auth" if is_auth_route else "api"
        key = f"rl:{bucket}:{client_ip}"
        count = get_cache(self.settings).increment_with_ttl(key, ttl_seconds=60)

        if count > limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": "60", "X-RateLimit-Limit": str(limit)},
                content={
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": "Too many requests. Please retry shortly.",
                        "details": {"limit_per_minute": limit},
                        "request_id": request_id_ctx.get(),
                    }
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - count))
        return response
