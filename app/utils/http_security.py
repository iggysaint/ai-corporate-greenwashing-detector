"""ASGI middleware protecting the public API: headers, rate limits and analysis concurrency."""

import asyncio
from collections import OrderedDict, deque
import logging
import re
import time
from typing import Deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

# Routes that can trigger a filing/report download, parsing or full evaluation.
HEAVY_PATH = re.compile(
    r"^/api/v1/(?:gse/companies/[^/]+/(?:documents|analyze|score(?:/breakdown)?)"
    r"|companies/[^/]+/(?:filings/latest/document.*|claims.*|evidence.*|evaluations.*|score(?:/breakdown)?))/?$"
)

DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")
WINDOW_SECONDS = 60.0
MAX_TRACKED_CLIENTS = 10_000


def is_heavy(path: str) -> bool:
    return bool(HEAVY_PATH.match(path))


def client_ip(scope: Scope, trusted_proxy_hops: int) -> str:
    """Resolve the caller's address.

    X-Forwarded-For can be forged by the caller, so it is ignored unless the deployment declares how many
    trusted proxies sit in front. The address is then read that many entries from the right, which is the
    part the trusted proxies wrote.
    """
    if trusted_proxy_hops > 0:
        forwarded = Headers(scope=scope).get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= trusted_proxy_hops:
            return parts[-trusted_proxy_hops]
    client = scope.get("client")
    return client[0] if client else "unknown"


class SecurityHeadersMiddleware:
    """Add defensive headers and turn unexpected exceptions into a generic JSON 500."""

    def __init__(self, app: ASGIApp, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False
        is_docs = scope["path"].startswith(DOCS_PATHS)

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Cache-Control"] = "no-store"
                if not is_docs:  # Swagger UI (development only) loads its own scripts
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if self.hsts:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope["path"])
            if started:
                raise
            response = JSONResponse(
                {"detail": "The server hit an unexpected error.", "error": "internal_error"}, status_code=500
            )
            await response(scope, receive, send_with_headers)


class RateLimitMiddleware:
    """Per-client sliding-window limits plus a cap on simultaneous analyses (single process)."""

    def __init__(
        self,
        app: ASGIApp,
        requests_per_minute: int = 120,
        analyses_per_minute: int = 20,
        max_concurrent_analyses: int = 2,
        queue_timeout_seconds: float = 30.0,
        trusted_proxy_hops: int = 0,
    ) -> None:
        self.app = app
        self.general_limit = requests_per_minute
        self.heavy_limit = analyses_per_minute
        self.queue_timeout = queue_timeout_seconds
        self.hops = trusted_proxy_hops
        self._hits: "OrderedDict[str, Deque[float]]" = OrderedDict()
        self._slots = asyncio.Semaphore(max_concurrent_analyses)

    def _retry_after(self, key: str, limit: int) -> int:
        """Record a hit. Returns 0 if allowed, else seconds until the next request is accepted."""
        now = time.monotonic()
        hits = self._hits.setdefault(key, deque())
        self._hits.move_to_end(key)
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return max(1, int(WINDOW_SECONDS - (now - hits[0])) + 1)
        hits.append(now)
        while len(self._hits) > MAX_TRACKED_CLIENTS:
            self._hits.popitem(last=False)
        return 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/health":
            await self.app(scope, receive, send)
            return

        ip = client_ip(scope, self.hops)
        heavy = is_heavy(scope["path"])
        wait = self._retry_after(f"all:{ip}", self.general_limit)
        if not wait and heavy:
            wait = self._retry_after(f"heavy:{ip}", self.heavy_limit)
        if wait:
            await JSONResponse(
                {"detail": f"Too many requests. Try again in {wait} seconds.", "error": "rate_limited"},
                status_code=429,
                headers={"Retry-After": str(wait)},
            )(scope, receive, send)
            return

        if not heavy:
            await self.app(scope, receive, send)
            return

        try:
            await asyncio.wait_for(self._slots.acquire(), timeout=self.queue_timeout)
        except asyncio.TimeoutError:
            await JSONResponse(
                {"detail": "The server is busy with other analyses. Try again shortly.", "error": "server_busy"},
                status_code=503,
                headers={"Retry-After": "30"},
            )(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            self._slots.release()
